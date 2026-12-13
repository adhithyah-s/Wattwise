"""Store the hosted demo as a versioned SQLite snapshot in private Blob."""
import gzip
import os
import sqlite3
import time
from tempfile import TemporaryDirectory
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import urlsplit

import httpx
from fastapi import HTTPException
from .storage import SCHEMA

BLOB_API = "https://vercel.com/api/blob"
OBJECT_NAME = "simulator/active.sqlite3.gz"
SEED = Path(__file__).with_name("seed.sqlite3.gz")


# A warm serverless instance keeps the last snapshot it saw. The etag check below still runs on every
# request, so a cached copy is only reused while it is the current version.
_last = (None, None)  # replace the version and bytes together


def _norm(tag):
    return (tag or "").strip().removeprefix("W/").strip('"')


# Blob content can lag the metadata for a moment after an overwrite (the edge still serves the previous
# version), and a concurrent writer may commit between the two reads. Retry with a cache-busting query and
# fresh metadata until both agree, instead of failing the request (this used to surface at login).
LOAD_ATTEMPTS = 8


class SnapshotConflict(HTTPException):
    """The conditional upload was refused. The candidate never became current."""

    def __init__(self):
        super().__init__(409, "The simulation changed in another window. Refresh and try again.")


def load_snapshot(client, attempts=LOAD_ATTEMPTS, sleep=time.sleep):
    global _last
    for attempt in range(attempts):
        metadata = client.get(BLOB_API, params={"url": OBJECT_NAME})
        if metadata.status_code == 404:
            return SEED.read_bytes(), None
        metadata.raise_for_status()
        item = metadata.json()
        version, packed = _last
        if item.get("etag") and item["etag"] == version:
            return packed, version
        url = item["url"]
        target = urlsplit(url)
        if target.scheme != "https" or not (target.hostname or "").endswith(".private.blob.vercel-storage.com"):
            raise RuntimeError("Invalid private store URL")
        response = client.get(url, params={"cache": "0", "v": f"{_norm(item.get('etag'))}-{attempt}"},
                              headers={"Cache-Control": "no-cache"})
        response.raise_for_status()
        # Never publish bytes under another version or use it to authorize a write.
        etag = item.get("etag") or response.headers["etag"]
        body_etag = response.headers.get("etag")
        if not body_etag or _norm(body_etag) == _norm(etag):
            _last = (etag, response.content)
            return response.content, etag
        sleep(min(0.25 * (attempt + 1), 1.5))
    raise HTTPException(409, "The simulation changed while loading. Refresh and try again.")


def store_snapshot(client, payload, etag):
    headers = {
        "x-add-random-suffix": "0",
        "x-vercel-blob-access": "private",
        "x-content-type": "application/octet-stream",
        "x-cache-control-max-age": "0",
        "x-allow-overwrite": "1" if etag else "0",
    }
    if etag:
        headers["x-if-match"] = etag
    response = client.put(BLOB_API, params={"pathname": OBJECT_NAME}, headers=headers, content=payload)
    if response.status_code in (409, 412):
        raise SnapshotConflict()
    response.raise_for_status()


@contextmanager
def cloud_transaction(write):
    headers = {"Authorization": "Bearer " + os.environ["BLOB_READ_WRITE_TOKEN"], "x-api-version": "12"}
    with httpx.Client(headers=headers, timeout=25) as client, TemporaryDirectory() as directory:
        packed, etag = load_snapshot(client)
        path = Path(directory) / "snapshot.sqlite3"
        path.write_bytes(gzip.decompress(packed))
        db = sqlite3.connect(path)
        try:
            db.row_factory = sqlite3.Row
            db.execute("BEGIN")
            # Existing hosted snapshots receive the same schema upgrades as local databases.
            for statement in SCHEMA.split(";"):
                if statement.strip():
                    db.execute(statement)
            if write:
                from .ingestion import redact_legacy
                redact_legacy(db)
            if write and db.execute("PRAGMA user_version").fetchone()[0] < 1:
                from .main import reset
                from .simulator import ROOMS
                from .storage import active
                run = active(db)
                rooms = {row[0] for row in db.execute(
                    "SELECT DISTINCT room FROM simulation_readings WHERE run=?", (run["id"],)
                )} if run else set()
                if rooms != set(ROOMS):
                    reset(db)
                db.execute("PRAGMA user_version=1")
            yield db
            db.commit()
            changed = write and db.total_changes
        finally:
            db.close()
        if changed:
            store_snapshot(client, gzip.compress(path.read_bytes(), compresslevel=1), etag)
