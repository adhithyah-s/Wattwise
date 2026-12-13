"""Short-lived immutable report copies on the same local SQLite file as sessions."""
import json
import os
import time
import zlib

from fastapi import HTTPException

from . import accounts, auth, live, memberships, prospective
from .storage import transaction

# These triggers are local. The hosted adapter does not serve companion reports.
def initialize(db):
    live.initialize(db)
    db.execute(accounts.ACTION_TABLE)
    db.execute(auth.ACCOUNT_TABLE)
    memberships.initialize(db)
    prospective.initialize(db)
    db.execute("""CREATE TABLE IF NOT EXISTS report_copies (
        token TEXT NOT NULL, run TEXT NOT NULL, snapshot TEXT NOT NULL, created REAL NOT NULL,
        expires REAL NOT NULL, reuse TEXT, payload BLOB NOT NULL, PRIMARY KEY(token,run,snapshot))""")
    db.execute("CREATE INDEX IF NOT EXISTS report_reuse ON report_copies(token,reuse,created)")
    db.execute("CREATE INDEX IF NOT EXISTS report_expiry ON report_copies(expires)")
    db.execute("""CREATE TABLE IF NOT EXISTS report_changes (
        owner TEXT PRIMARY KEY, generation INTEGER NOT NULL)""")
    db.execute("""CREATE TABLE IF NOT EXISTS forecast_jobs (
        owner TEXT PRIMARY KEY, id TEXT UNIQUE NOT NULL, revision INTEGER NOT NULL,
        generation INTEGER NOT NULL, model TEXT NOT NULL, status TEXT NOT NULL,
        queued REAL NOT NULL, lease REAL, attempts INTEGER NOT NULL DEFAULT 0, result TEXT)""")
    db.execute("""CREATE TRIGGER IF NOT EXISTS clear_forecast AFTER DELETE ON analyst_accounts
                  BEGIN DELETE FROM forecast_jobs WHERE owner=OLD.campus_id; END""")
    for table in ("campus_samples", "campus_manual", "campus_actions", "campus_rates"):
        for operation, row in (("INSERT", "NEW"), ("UPDATE", "NEW"), ("DELETE", "OLD")):
            db.execute(f"""CREATE TRIGGER IF NOT EXISTS track_{table}_{operation}
                AFTER {operation} ON {table}
                BEGIN
                    INSERT INTO report_changes VALUES ({row}.owner,1)
                    ON CONFLICT(owner) DO UPDATE SET generation=generation+1;
                END""")
    db.execute("""CREATE TRIGGER IF NOT EXISTS clear_reports AFTER DELETE ON sessions
                  BEGIN DELETE FROM report_copies WHERE token=OLD.token; END""")
    db.execute("""CREATE TRIGGER IF NOT EXISTS clear_run_reports AFTER DELETE ON demo_sessions
                  BEGIN DELETE FROM report_copies WHERE token=OLD.token AND run=OLD.run; END""")
    db.execute("""CREATE TRIGGER IF NOT EXISTS clear_report_generation AFTER DELETE ON analyst_accounts
                  BEGIN DELETE FROM report_changes WHERE owner=OLD.campus_id; END""")
    db.execute("DELETE FROM report_copies WHERE expires<=?", (time.time(),))


def ready():
    # Some local tools create databases without the FastAPI lifespan.
    with transaction() as db:
        if db.execute("SELECT 1 FROM sqlite_master WHERE name='trial_days'").fetchone():
            return
    with transaction(True) as db:
        initialize(db)


def version(db, owner):
    row = db.execute("""SELECT a.revision,coalesce(c.generation,0)
                        FROM analyst_accounts a LEFT JOIN report_changes c ON c.owner=a.campus_id
                        WHERE a.campus_id=?""", (owner,)).fetchone()
    if not row:
        raise HTTPException(404, "Campus no longer available.")
    return tuple(row)


def fetch(db, token, run, now, *, snapshot=None, reuse=None):
    if snapshot:
        row = db.execute("""SELECT payload FROM report_copies
                            WHERE token=? AND run=? AND snapshot=? AND expires>?""",
                         (token, run, snapshot, now)).fetchone()
    else:
        row = db.execute("""SELECT payload FROM report_copies
                            WHERE token=? AND run=? AND reuse=? AND created>? AND expires>?
                            ORDER BY created DESC LIMIT 1""", (token, run, reuse, now - 30, now)).fetchone()
    if not row:
        if snapshot:
            raise HTTPException(409, "Snapshot unavailable. Refresh this report to get a new snapshot.")
        return None
    return json.loads(zlib.decompress(row[0]))


def save(token, run, result, reuse):
    packed = zlib.compress(json.dumps(result, allow_nan=False, separators=(",", ":")).encode(), level=3)
    ttl = max(30, min(28800, int(os.getenv("WATTWISE_REPORT_TTL_SECONDS", "900"))))
    now = time.time()
    with transaction(True) as db:
        # A logout, account removal or reset during computation must win.
        if not db.execute("SELECT 1 FROM sessions WHERE token=?", (token,)).fetchone():
            raise HTTPException(401, "Session no longer active.")
        if run and not db.execute("SELECT 1 FROM demo_sessions WHERE token=? AND run=?", (token, run)).fetchone():
            raise HTTPException(409, "The demo has been reset. Refresh your report.")
        db.execute("DELETE FROM report_copies WHERE expires<=?", (now,))
        db.execute("INSERT OR IGNORE INTO report_copies VALUES (?,?,?,?,?,?,?)",
                   (token, run, result["snapshot"], now, now + ttl, reuse, packed))
