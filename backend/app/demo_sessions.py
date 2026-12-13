"""Disposable simulations keyed by the server-side session digest."""
from datetime import timedelta
import os
from uuid import uuid4

from fastapi import HTTPException

from . import forecasting, simulator


def seed(db):
    """Only this module can create a seed. Never adopt a pre-existing user's run."""
    row = db.execute("SELECT run FROM demo_seed WHERE id=1").fetchone()
    if row:
        return row[0]
    run = simulator.new_run(db)
    forecasting.save(db, run, simulator.START)
    db.execute("INSERT INTO demo_seed VALUES(1,?)", (run,))
    return run


def current(db, admin):
    row = db.execute("""SELECT r.* FROM demo_sessions d JOIN runs r ON r.id=d.run
                        WHERE d.token=?""", (admin["token"],)).fetchone()
    if row is None:
        raise HTTPException(409, "No active simulation for this session. Sign in again.")
    return row


def _discard(db, run):
    # Never touch legacy unowned runs, imported measurements or analyst records.
    if not db.execute("SELECT 1 FROM demo_sessions WHERE run=?", (run,)).fetchone():
        return
    db.execute("DELETE FROM deferred_actions WHERE recommendation IN (SELECT id FROM recommendations WHERE run=?)", (run,))
    for table in ("demo_history", "savings", "events", "recommendations", "forecasts", "overrides", "switches", "readings", "demo_sessions"):
        db.execute(f"DELETE FROM {table} WHERE run=?", (run,))
    db.execute("DELETE FROM runs WHERE id=?", (run,))


def cleanup(db, now, *, preview=True):
    ttl = timedelta(minutes=max(1, int(os.getenv("WATTWISE_DEMO_IDLE_MINUTES", "120"))))
    rows = db.execute("""SELECT d.run FROM demo_sessions d LEFT JOIN sessions s ON d.token=s.token
                         WHERE d.touched<=? AND s.token IS NULL""", ((now - ttl).isoformat(),)).fetchall()
    if not preview:
        for row in rows:
            _discard(db, row[0])
    return len(rows)


def begin(db, token, now):
    """Called inside the same write transaction as sign-in or compare-and-reset."""
    cleanup(db, now, preview=False)
    source = seed(db)
    old = db.execute("SELECT run FROM demo_sessions WHERE token=?", (token,)).fetchone()
    run = uuid4().hex
    clock = simulator.START.isoformat()
    db.execute("INSERT INTO runs VALUES (?,?)", (run, clock))
    # Share the immutable seven-week history. Each session owns the mutable
    # current day and all subsequent actions. Old full-copy runs lack a mapping.
    boundary = simulator.MIDNIGHT.isoformat()
    db.execute("INSERT INTO demo_history VALUES (?,?,?)", (run, source, boundary))
    db.execute("""INSERT INTO readings SELECT ?,room,time,kw,occupants,temperature,quality
                  FROM readings WHERE run=? AND time>?""", (run, source, boundary))
    db.execute("INSERT INTO forecasts SELECT ?,issue,series FROM forecasts WHERE run=?", (run, source))
    if old:
        _discard(db, old[0])
    db.execute("INSERT INTO demo_sessions VALUES (?,?,?)", (token, run, now.isoformat()))
    return {"run": run, "clock": clock}
