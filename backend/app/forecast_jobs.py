"""One durable local peak calculation per analyst, shared by local server processes."""
import asyncio
import json
import logging
import secrets
import time

from fastapi import HTTPException

from . import accounts, live, report_store
from .storage import transaction

MODEL = "account-peak-v1"
LEASE_SECONDS = 300
MAX_ATTEMPTS = 3
DUE = "status='queued' OR (status='running' AND lease<=?)"
log = logging.getLogger(__name__)


def calculate(owner, setup, revision, tables, now):
    """Use the same issued curve as the optional impact view, with no weather request."""
    rooms = {r["room"]: r for r in tables["rooms"]}
    readings = [r for r in tables["readings"] if r.get("kw") not in (None, "")]
    args = (tables, rooms, readings, accounts.weekly_projection(readings), [], setup["tariff"],
            accounts.campus_zone(setup["timezone"]), (owner, revision), now)
    try:
        issued, _, _, peak = accounts.forecast_demand(*args)
    except (ImportError, OSError, RuntimeError):
        log.warning("Optional model unavailable. Checking complete weekly coverage.")
        issued, _, _, peak = accounts.forecast_demand(*args, weekly_only=True)
    return dict(issued=issued.isoformat(), peak=peak) if peak else None


def _current(db, row):
    return (row["model"] == MODEL and
            (row["revision"], row["generation"]) == report_store.version(db, row["owner"]))


def _public(db, row):
    status = row["status"] if _current(db, row) else "stale"
    return dict(id=row["id"], status=status, revision=row["revision"],
                forecast=json.loads(row["result"]) if status == "ready" else None)


def submit(owner):
    report_store.ready()
    with transaction(True) as db:
        row = db.execute("SELECT * FROM forecast_jobs WHERE owner=?", (owner,)).fetchone()
        if row and row["status"] not in ("failed", "stale") and _current(db, row):
            return _public(db, row)
        revision, generation = report_store.version(db, owner)
        job = secrets.token_hex(16)
        db.execute("""INSERT INTO forecast_jobs
                      (owner,id,revision,generation,model,status,queued)
                      VALUES (?,?,?,?,?,'queued',?) ON CONFLICT(owner) DO UPDATE SET
                      id=excluded.id, revision=excluded.revision, generation=excluded.generation,
                      model=excluded.model, status='queued', queued=excluded.queued,
                      lease=NULL, attempts=0, result=NULL""", (owner, job, revision, generation, MODEL, time.time()))
        return dict(id=job, status="queued", revision=revision, forecast=None)


def lookup(owner, job):
    with transaction() as db:
        row = db.execute("SELECT * FROM forecast_jobs WHERE owner=? AND id=?", (owner, job)).fetchone()
        if not row:
            raise HTTPException(404, "Forecast job unavailable.")
        return _public(db, row)


def cached(db, owner):
    row = db.execute("SELECT * FROM forecast_jobs WHERE owner=? AND status='ready'", (owner,)).fetchone()
    if row and _current(db, row):
        return json.loads(row["result"])


def run_one():
    """Claim under a short write lock. Train outside SQLite. A newer claim wins."""
    now = time.time()
    with transaction() as db:
        if not db.execute(f"SELECT 1 FROM forecast_jobs WHERE {DUE} LIMIT 1", (now,)).fetchone():
            return False
    with transaction(True) as db:
        row = db.execute(f"SELECT * FROM forecast_jobs WHERE {DUE} ORDER BY queued LIMIT 1", (now,)).fetchone()
        if not row:
            return False
        job, owner, attempt = row["id"], row["owner"], row["attempts"] + 1
        if attempt > MAX_ATTEMPTS or not _current(db, row):
            status = "failed" if attempt > MAX_ATTEMPTS else "stale"
            db.execute("UPDATE forecast_jobs SET status=?,lease=NULL WHERE id=?", (status, job))
            return True
        db.execute("UPDATE forecast_jobs SET status='running', attempts=?, lease=? WHERE id=?",
                   (attempt, now + LEASE_SECONDS, job))

    payload = None
    try:
        with transaction() as db:
            if not _current(db, row):
                status = "stale"
                inputs = None
            else:
                setup, revision, tables, *_ = accounts._campus_data(db, owner)
                inputs = (owner, setup, revision, tables, live.now())
        if inputs:
            forecast = calculate(*inputs)
            status = "ready" if forecast else "insufficient_data"
            if forecast:
                payload = json.dumps(forecast, allow_nan=False)
    except Exception:
        log.exception("Local peak calculation failed")
        status = "failed"

    with transaction(True) as db:
        if db.execute("SELECT 1 FROM forecast_jobs WHERE id=? AND attempts=? AND status='running'",
                      (job, attempt)).fetchone():
            if not _current(db, row):
                status, payload = "stale", None
            db.execute("UPDATE forecast_jobs SET status=?,lease=NULL,result=? WHERE id=?", (status, payload, job))
    return True


async def worker(stop):
    while not stop.is_set():
        try:
            if await asyncio.to_thread(run_one):
                continue
        except Exception:
            log.exception("Local forecast worker will retry")
        try:
            await asyncio.wait_for(stop.wait(), timeout=1)
        except TimeoutError:
            pass
