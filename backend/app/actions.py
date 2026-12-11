from .detection import evidence
from .simulator import ROOMS, STEP, state, switch_off


def record(db, rec, now, decision, outcome, reason, actor):
    db.execute("UPDATE recommendations SET status=? WHERE id=?", (outcome,rec["id"]))
    db.execute("INSERT INTO events VALUES (?,?,?,?,?,?,?)",
               (rec["id"],rec["run"],now.isoformat(),actor,decision,outcome,reason))


def revalidate(db, rec, now):
    """Fresh backend checks at decision time. Returns (passed, checks)."""
    occupants, equipment = state(db, rec["run"], rec["room"], now)
    device = next((d for d in equipment if d["id"] == rec["equipment"]), None)
    latest = db.execute("SELECT time,kw,quality FROM readings WHERE run=? AND room=? ORDER BY time DESC LIMIT 1",
                        (rec["run"], rec["room"])).fetchone()
    fresh = bool(latest and latest["time"] == now.isoformat() and latest["quality"] == "complete" and latest["kw"] is not None)
    proof = evidence(db, rec["run"], rec["room"], now)
    checks = [
        {"check": "Recommendation not expired", "passed": now.isoformat() < rec["expiry"],
         "detail": "Expires " + rec["expiry"][11:16] + " IST"},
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


def decide(db, rec, now, decision, actor="operator"):
    if rec["status"] == "pending":
        if decision == "reject":
            record(db,rec,now,decision,"rejected","Administrator kept the original schedule.",actor)
        else:
            passed, checks = revalidate(db, rec, now)
            if not passed:
                failed = "; ".join(c["check"] + " failed (" + c["detail"] + ")" for c in checks if not c["passed"])
                record(db,rec,now,decision,"blocked","Blocked at approval: " + failed + ".",actor)
            else:
                switch_off(db,rec)
                label = next(d["label"] for d in ROOMS[rec["room"]]["equipment"] if d["id"] == rec["equipment"])
                kept = ", ".join(d["label"] for d in ROOMS[rec["room"]]["equipment"] if d["essential"])
                record(db,rec,now,decision,"executed",f"{label} switched off at the interval boundary. {kept} remains powered.",actor)
    return dict(db.execute("SELECT * FROM events WHERE recommendation=?", (rec["id"],)).fetchone())


def expire(db, run, now):
    for rec in db.execute("SELECT * FROM recommendations WHERE run=? AND status='pending' AND expiry<=?",
                          (run,now.isoformat())).fetchall():
        record(db,rec,now,"expire","expired","Approval window closed. Recheck current evidence.","system")


def measure(db, run, start, end):
    for rec in db.execute("SELECT * FROM recommendations WHERE run=? AND status='executed' AND horizon>=?",
                          (run,end.isoformat())):
        _, reference = state(db,run,rec["room"],start,reference=True)
        actual = db.execute("SELECT kw FROM readings WHERE run=? AND room=? AND time=?",
                            (run,rec["room"],end.isoformat())).fetchone()[0]
        db.execute("INSERT OR IGNORE INTO savings VALUES (?,?,?,?,?)",
                   (run,rec["id"],end.isoformat(),sum(d["current_kw"] for d in reference)*0.25,actual*0.25))
