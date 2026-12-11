import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
 id TEXT PRIMARY KEY, clock TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS readings (
 run TEXT, room TEXT, time TEXT, kw REAL, occupants INTEGER, temperature REAL, quality TEXT,
 PRIMARY KEY(run,room,time)
);
CREATE TABLE IF NOT EXISTS overrides (
 run TEXT, room TEXT, occupants INTEGER, PRIMARY KEY(run,room)
);
CREATE TABLE IF NOT EXISTS switches (
 run TEXT, room TEXT, equipment TEXT, until_time TEXT, PRIMARY KEY(run,room,equipment)
);
CREATE TABLE IF NOT EXISTS recommendations (
 id TEXT PRIMARY KEY, run TEXT, room TEXT, issued TEXT, expiry TEXT, horizon TEXT,
 equipment TEXT, evidence TEXT, plans TEXT, status TEXT
);
CREATE TABLE IF NOT EXISTS events (
 recommendation TEXT PRIMARY KEY, run TEXT, time TEXT, actor TEXT, decision TEXT, outcome TEXT, reason TEXT
);
CREATE TABLE IF NOT EXISTS savings (
 run TEXT, recommendation TEXT, time TEXT, reference_kwh REAL, actual_kwh REAL,
 PRIMARY KEY(run,recommendation,time)
);
CREATE TABLE IF NOT EXISTS sessions (
 token TEXT PRIMARY KEY, campus_id TEXT, csrf TEXT, issued TEXT, last_seen TEXT, expires TEXT
);
CREATE TABLE IF NOT EXISTS measurements (
 room TEXT, interval_end TEXT, kw REAL, occupants INTEGER, temperature_c REAL, source TEXT, received TEXT,
 PRIMARY KEY(room, interval_end)
);
CREATE TABLE IF NOT EXISTS quarantine (
 received TEXT, source TEXT, row_index INTEGER, room TEXT, raw TEXT, reason TEXT
);
CREATE TABLE IF NOT EXISTS login_attempts (
 campus_id TEXT, client TEXT, time REAL
);
CREATE INDEX IF NOT EXISTS login_attempts_id ON login_attempts(campus_id, time);
CREATE INDEX IF NOT EXISTS readings_room_time ON readings(run, room, time);
CREATE TABLE IF NOT EXISTS forecasts (
 run TEXT, issue TEXT, series TEXT NOT NULL, PRIMARY KEY(run,issue)
);
"""


@contextmanager
def transaction(write=False):
    if os.getenv("WATTWISE_HOSTED") == "1":
        from .hosted_storage import cloud_transaction
        with cloud_transaction(write) as db:
            yield db
        return
    path = Path(os.getenv("WATTWISE_DB", ROOT / "runtime" / "wattwise.sqlite3"))
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path, timeout=30)
    db.row_factory = sqlite3.Row
    try:
        db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        yield db
        db.commit()
    finally:
        db.close()


def active(db):
    return db.execute("SELECT * FROM runs ORDER BY rowid DESC LIMIT 1").fetchone()

