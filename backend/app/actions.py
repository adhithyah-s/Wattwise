import json
from datetime import datetime

from .detection import evidence
from .planner import selected_plan
from .simulator import ROOMS, STEP, state, switch_off


def record(db, rec, now, decision, outcome, reason, actor):
    db.execute("UPDATE recommendations SET status=? WHERE id=?", (outcome,rec["id"]))
    # A deferred approval has one event throughout its lifecycle. The original
    # approval and due times remain in deferred_actions after the event resolves.
    db.execute("""INSERT INTO events VALUES (?,?,?,?,?,?,?)
                  ON CONFLICT(recommendation) DO UPDATE SET
                    time=excluded.time, actor=excluded.actor, decision=excluded.decision,
                    outcome=excluded.outcome, reason=excluded.reason
                  WHERE events.outcome='deferred'""",
               (rec["id"],rec["run"],now.isoformat(),actor,decision,outcome,reason))


def revalidate(db, rec, now, *, due=None):
    """Fresh backend checks at decision time. Returns (passed, checks)."""
    occupants, equipment = state(db, rec["run"], rec["room"], now)
    device = next((d for d in equipment if d["id"] == rec["equipment"]), None)
    latest = db.execute("SELECT time,kw,quality FROM simulation_readings WHERE run=? AND room=? ORDER BY time DESC LIMIT 1",
                        (rec["run"], rec["room"])).fetchone()
    fresh = bool(latest and latest["time"] == now.isoformat() and latest["quality"] == "complete" and latest["kw"] is not None)
    proof = evidence(db, rec["run"], rec["room"], now)
    timing = ({"check": "Recommendation not expired", "passed": now.isoformat() < rec["expiry"],
               "detail": "Expires " + rec["expiry"][11:16] + " IST"} if due is None else
              {"check": "Scheduled execution time", "passed": now.isoformat() == due,
               "detail": "Scheduled for " + due[11:16] + " IST"})
    checks = [
        timing,
        {"check": "Time left to save energy", "passed": (now + STEP).isoformat() <= rec["horizon"],
         "detail": "Horizon ends at " + rec["horizon"][11:16] + " IST"},
        {"check": "Room still unoccupied", "passed": occupants == 0, "detail": f"{occupants} people (simulated)"},
        {"check": "Evidence fresh", "passed": fresh,
         "detail": ("Latest reading " + latest["time"][11:16] + " IST, " + str(latest["quality"])) if latest else "No reading"},
        {"check": "Equipment permits shutdown and is not essential",
         "passed": bool(device and not device["essential"] and "shutdown" in device["permitted"]),
         "detail": device["label"] if device else "Equipment not found"},
        {"check": "Two qualifying empty intervals still hold", "passed": bool(proof and proof[1]["id"] == rec["equipment"]),
         "detail": "Detector re-run on current readings"},
    ]
    return all(c["passed"] for c in checks), checks


def _approve(db, rec, now, actor, *, due=None):
    plan = selected_plan(json.loads(rec["plans"]))
    action = plan and plan["action"]
    passed, checks = revalidate(db, rec, now, due=due)
    if not passed:
        failed = ". ".join(c["check"] + " failed (" + c["detail"] + ")" for c in checks if not c["passed"])
        stage = "approval" if due is None else "scheduled execution"
        record(db, rec, now, "approve", "blocked", f"Blocked at {stage}. {failed}.", actor)
    elif action not in ("Shut down now", "Defer 15 min", "Keep running") or (
            due is not None and action != "Defer 15 min"):
        record(db, rec, now, "approve", "blocked", "No valid selected plan. Equipment left running.", actor)
    elif action == "Keep running" or plan["saving"] <= 0:
        record(db, rec, now, "approve", "kept", "Original schedule kept. No shutdown scheduled.", actor)
    elif action == "Defer 15 min" and due is None:
        execute_at = now + STEP
        if execute_at + STEP > datetime.fromisoformat(rec["horizon"]):
            record(db, rec, now, "approve", "kept", "No full interval remains after deferral.", actor)
            return
        db.execute("INSERT INTO deferred_actions VALUES (?,?,?,?)",
                   (rec["id"], now.isoformat(), execute_at.isoformat(), actor))
        record(db, rec, now, "approve", "deferred",
               f"Shutdown scheduled for {execute_at:%H:%M} IST after a new occupancy and meter check.", actor)
    else:
        switch_off(db, rec)
        equipment = ROOMS[rec["room"]]["equipment"]
        label = next(d["label"] for d in equipment if d["id"] == rec["equipment"])
        kept = ", ".join(d["label"] for d in equipment if d["essential"])
        record(db, rec, now, "approve", "executed",
               f"{label} switched off at the interval boundary. {kept} remains powered.", actor)


def decide(db, rec, now, decision, actor="operator"):
    if rec["status"] == "pending":
        if decision == "reject":
            record(db,rec,now,decision,"rejected","Administrator kept the original schedule.",actor)
        else:
            _approve(db, rec, now, actor)
    return dict(db.execute("SELECT * FROM events WHERE recommendation=?", (rec["id"],)).fetchone())


def execute_due(db, run, now):
    rows = db.execute("""SELECT r.*, d.execute_at, d.actor FROM recommendations r
                         JOIN deferred_actions d ON r.id=d.recommendation
                         WHERE r.run=? AND r.status='deferred' AND d.execute_at<=?""",
                      (run, now.isoformat())).fetchall()
    for rec in rows:
        _approve(db, rec, now, rec["actor"], due=rec["execute_at"])


def expire(db, run, now):
    for rec in db.execute("SELECT * FROM recommendations WHERE run=? AND status='pending' AND expiry<=?",
                          (run,now.isoformat())).fetchall():
        record(db,rec,now,"expire","expired","Approval window closed. Recheck current evidence.","system")


def measure(db, run, start, end):
    for rec in db.execute("""SELECT r.* FROM recommendations r JOIN events e ON e.recommendation=r.id
                             WHERE r.run=? AND r.status='executed' AND e.time<=? AND r.horizon>=?""",
                          (run, start.isoformat(), end.isoformat())):
        _, reference = state(db,run,rec["room"],start,reference=True)
        reading = db.execute("SELECT kw FROM simulation_readings WHERE run=? AND room=? AND time=? AND quality='complete'",
                             (run, rec["room"], end.isoformat())).fetchone()
        if not reading or reading["kw"] is None:
            continue
        actual = reading["kw"]
        db.execute("INSERT OR IGNORE INTO savings VALUES (?,?,?,?,?)",
                   (run,rec["id"],end.isoformat(),sum(d["current_kw"] for d in reference)*0.25,actual*0.25))
