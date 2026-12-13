"""Store the single-operator demo as a versioned SQLite snapshot in private Blob."""
import gzip
import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import urlsplit

import httpx
from fastapi import HTTPException

BLOB_API = "https://vercel.com/api/blob"
OBJECT_NAME = "simulator/active.sqlite3.gz"
SEED = Path(__file__).with_name("seed.sqlite3.gz")


# A warm serverless instance keeps the last snapshot it saw. The etag check below still runs on every
# request, so a cached copy is only reused while it is the current version.
_last = {"etag": None, "packed": None}


def load_snapshot(client):
    metadata = client.get(BLOB_API, params={"url": OBJECT_NAME})
    if metadata.status_code == 404:
        return SEED.read_bytes(), None
    metadata.raise_for_status()
    item = metadata.json()
    if item.get("etag") and item["etag"] == _last["etag"]:
        return _last["packed"], item["etag"]
    url = item["url"]
    target = urlsplit(url)
    if target.scheme != "https" or not (target.hostname or "").endswith(".private.blob.vercel-storage.com"):
        raise RuntimeError("Invalid private store URL")
    response = client.get(url, params={"cache": "0"})
    response.raise_for_status()
    _last.update(etag=item["etag"], packed=response.content)
    return response.content, item["etag"]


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
        raise HTTPException(409, "The simulation changed in another window. Refresh and try again.")
    response.raise_for_status()


@contextmanager
def cloud_transaction(write):
    headers = {"Authorization": "Bearer " + os.environ["BLOB_READ_WRITE_TOKEN"], "x-api-version": "12"}
    with httpx.Client(headers=headers, timeout=25) as client:
        packed, etag = load_snapshot(client)
        db = sqlite3.connect(":memory:")
        try:
            db.deserialize(gzip.decompress(packed))
            db.row_factory = sqlite3.Row
            db.execute("BEGIN")
            yield db
            db.commit()
            if write and db.total_changes:
                store_snapshot(client, gzip.compress(db.serialize(), compresslevel=1), etag)
        finally:
            db.close()
