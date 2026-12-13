import json
from datetime import datetime, timedelta
from uuid import uuid4

from .planner import compare, selected_plan
from .simulator import ROOMS, STEP, at_minute, sessions, state


def evidence(db, run, key, now):
    room = ROOMS[key]
    spans = sessions(key, now.date())
    if not spans or not (room["session"] or room.get("timetable_room")) or now.weekday() >= 5:
        return None
    end = at_minute(now,spans[-1][1])
    # Timetable rooms have no fixed closing time: staff usually switch off within 90 minutes of the last class.
    horizon = at_minute(now,room["base_end"]) if room["base_end"] else end + timedelta(minutes=90)
    # Compare and measure only complete quarter hours before the end of the window.
    horizon = now + ((horizon - now) // STEP) * STEP
    if now - 2 * STEP < end or now >= horizon:
        return None
    occupants, equipment = state(db,run,key,now)
    eligible = [d for d in equipment if not d["essential"] and "shutdown" in d["permitted"] and d["current_kw"] > 0]
    if occupants or not eligible:
        return None
    rows = [dict(r) for r in db.execute(
        "SELECT time,kw,occupants,quality FROM simulation_readings WHERE run=? AND room=? ORDER BY time DESC LIMIT 2",(run,key))]
    if len(rows) != 2 or any(row["time"] != (now-i*STEP).isoformat() or
        row["quality"] != "complete" or row["occupants"] != 0 or
        row["kw"] is None or row["kw"] <= room["idle_kw"] + 0.05 for i,row in enumerate(rows)):
        return None
    return {"readings":rows[::-1],"idle_kw":room["idle_kw"],"equipment":equipment,
            "session_end":end.isoformat()},eligible[0],horizon


def return_history(db, run, key, now):
    """Observed share of past scheduled days on which someone came back after the room had been
    empty for two intervals following the session. Laplace-smoothed so it is never exactly 0 or 1."""
    room = ROOMS[key]
    days = returns = 0
    day = now.date() - timedelta(days=1)
    start = now - timedelta(weeks=7)
    while day >= start.date():
        spans = sessions(key, day)
        if spans and (room["session"] or room.get("timetable_room")):
            t0 = datetime.combine(day, datetime.min.time(), tzinfo=now.tzinfo)
            begin = t0 + timedelta(minutes=spans[-1][1]) + 3 * STEP
            end = t0 + timedelta(minutes=room["base_end"] or spans[-1][1] + 90)
            row = db.execute("SELECT MAX(occupants) FROM simulation_readings WHERE run=? AND room=? AND time>=? AND time<=?",
                             (run, key, begin.isoformat(), end.isoformat())).fetchone()
            if row[0] is not None:
                days += 1
                returns += row[0] > 0
        day -= timedelta(days=1)
    return {"days": days, "returns": returns, "p_return": (returns + 1) / (days + 2)}


def scan(db, run, now):
    for key in ROOMS:
        result = evidence(db,run,key,now)
        if not result:
            continue
        proof, device, horizon = result
        prior = db.execute("""SELECT 1 FROM recommendations WHERE run=? AND room=? AND horizon=?
                              AND status IN ('pending','deferred','executed','rejected','kept')""",(run,key,horizon.isoformat())).fetchone()
        if prior:
            continue
        history = return_history(db, run, key, now)
        proof["return_history"] = history
        plans = compare(proof["equipment"],device,(horizon-now).total_seconds()/3600, history["p_return"])
        chosen = selected_plan(plans)
        if not chosen or chosen["action"] == "Keep running" or chosen["saving"] <= 0:
            continue
        db.execute("INSERT INTO recommendations VALUES (?,?,?,?,?,?,?,?,?,?)",
                   (uuid4().hex,run,key,now.isoformat(),(now+STEP).isoformat(),horizon.isoformat(),
                    device["id"],json.dumps(proof),json.dumps(plans),"pending"))

