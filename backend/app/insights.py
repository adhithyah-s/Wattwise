"""Operational insights for the demo campus: waste split by cause, forecast-residual anomalies,
a room-by-hour heatmap, work orders and a Brick Schema export.

Everything is computed from the simulated readings, the verified timetable/calendar and the
day-ahead forecaster. Nothing here changes equipment."""
from datetime import datetime, timedelta

from . import college, config, forecasting, planner
from .simulator import ROOMS, STEP, sessions

CAUSES = {
    "after_hours": "After the last class",
    "before_class": "Before the first class",
    "empty_class": "Scheduled class, room empty",
    "non_teaching_day": "Weekend or holiday",
}


def _cause(key, start):
    """Why load above idle in an empty room counts as waste, from the schedule alone."""
    ctx = college.day_context(start.date())
    spans = sessions(key, start.date())
    if start.weekday() >= 5 or not ctx["instructional"] or not spans:
        return "non_teaching_day"
    m = start.hour * 60 + start.minute
    if any(s <= m < e for s, e in spans):
        return "empty_class"
    if m < spans[0][0]:
        return "before_class"
    if m >= spans[-1][1]:
        return "after_hours"
    return "empty_class"  # gap between classes counts with scheduled-but-empty time


def waste_by_cause(db, run, now, days=7):
    """Excess energy (load above idle while nobody is in the room) per room and cause, last `days` days."""
    since = now - timedelta(days=days)
    out = {k: {"room": k, "name": r["name"], "kwh": 0.0, "causes": {c: 0.0 for c in CAUSES}} for k, r in ROOMS.items()}
    for key, room in ROOMS.items():
        if all(d["essential"] for d in room["equipment"]):
            continue  # essential load is never waste
        for t, kw, occ in db.execute("SELECT time,kw,occupants FROM simulation_readings WHERE run=? AND room=? AND time>? AND time<=?",
                                     (run, key, since.isoformat(), now.isoformat())):
            if kw is None or occ:
                continue
            excess = kw - room["idle_kw"]
            if excess <= 0.05:
                continue
            cause = _cause(key, datetime.fromisoformat(t) - STEP)
            out[key]["causes"][cause] += excess * 0.25
            out[key]["kwh"] += excess * 0.25
    totals = {c: 0.0 for c in CAUSES}
    for r in out.values():
        r["kwh"] = round(r["kwh"], 2)
        for c in CAUSES:
            r["causes"][c] = round(r["causes"][c], 2)
            totals[c] += r["causes"][c]
        r["impact"] = config.impact(r["kwh"])
    total = sum(totals.values())
    return {"days": days, "labels": CAUSES, "rooms": sorted(out.values(), key=lambda r: -r["kwh"]),
            "totals": {c: {"kwh": round(v, 2), "share": round(v / total, 3) if total else 0, **{"inr": round(v * config.TARIFF_INR_PER_KWH, 2)}}
                       for c, v in totals.items()},
            "total": config.impact(total),
            "method": "Load above the room's idle level while the simulated occupancy is zero, split by what the timetable and calendar say about that interval."}


def anomalies(db, run, now, hours=24):
    """Intervals whose metered load falls far outside the day-ahead forecast. The threshold is the wider of
    the room's 80% prediction band and 3 x its held-out RMSE, so ordinary forecast error is not flagged."""
    _, evaluation = forecasting.train()
    targets = [now - STEP * n for n in range(hours * 4 - 1, -1, -1)]
    found = []
    for key, room in ROOMS.items():
        actual = {r[0]: r[1] for r in db.execute("SELECT time,kw FROM simulation_readings WHERE run=? AND room=? AND time>=? AND time<=?",
                                                  (run, key, targets[0].isoformat(), now.isoformat()))}
        predicted, _, x = forecasting.predict(db, run, key, targets)
        lo, hi = forecasting.interval(key, x)
        rmse = evaluation["rooms"][key]["model_rmse_kw"]
        for i, t in enumerate(targets):
            a = actual.get(t.isoformat())
            if a is None:
                continue
            p = predicted[i]
            upper = max(hi[i] if hi else p, p + 3 * rmse)
            lower = min(lo[i] if lo else p, p - 3 * rmse)
            if a > upper or a < lower:
                start = t - STEP
                scheduled = any(s <= start.hour * 60 + start.minute < e for s, e in sessions(key, start.date()))
                kind = ("Below forecast: possible meter fault, outage or equipment off" if a < lower else
                        "Above forecast during scheduled use" if scheduled else "Above forecast with no scheduled use")
                found.append({"room": key, "name": room["name"], "time": t.isoformat(), "actual_kw": round(a, 2),
                              "predicted_kw": round(p, 2), "threshold_kw": round(upper if a > upper else lower, 2),
                              "residual_kw": round(a - p, 2), "kind": kind,
                              "score": round(abs(a - p) / rmse, 1) if rmse else None})
    found.sort(key=lambda r: -(r["score"] or 0))
    return {"hours": hours, "items": found[:25], "count": len(found),
            "method": ("Forecast-residual detection: flag an interval when the metered load lies outside both the room's "
                       "80% prediction band and ±3 × its held-out RMSE. Catches faults the timetable cannot explain.")}


def heatmap(db, run, now):
    """Average kW per room and hour of day over the last 7 days."""
    since = now - timedelta(days=7)
    cells = {k: [[0.0, 0] for _ in range(24)] for k in ROOMS}
    for room, t, kw in db.execute("SELECT room,time,kw FROM simulation_readings WHERE run=? AND time>? AND time<=?",
                                  (run, since.isoformat(), now.isoformat())):
        if kw is None or room not in cells:
            continue
        h = (datetime.fromisoformat(t) - STEP).hour
        cells[room][h][0] += kw
        cells[room][h][1] += 1
    rows = [{"room": k, "name": ROOMS[k]["name"], "kw": [round(s / n, 2) if n else None for s, n in cells[k]]} for k in ROOMS]
    peak = max((v for r in rows for v in r["kw"] if v is not None), default=0)
    return {"rows": rows, "max_kw": peak, "days": 7}


def work_orders(db, run, now):
    """Facilities work orders drafted from the evidence: one per pending or executed recommendation, plus one per
    room with repeated waste of the same cause. Template text only, no LLM."""
    orders = []
    for rec in db.execute("SELECT * FROM recommendations WHERE run=? AND status IN ('pending','executed') ORDER BY issued", (run,)):
        import json
        plans = json.loads(rec["plans"])
        best = planner.selected_plan(plans)
        if not best:
            continue
        room = ROOMS[rec["room"]]
        device = next((d["label"] for d in room["equipment"] if d["id"] == rec["equipment"]), rec["equipment"])
        orders.append({"id": "WO-" + rec["id"][:6].upper(), "room": room["name"], "priority": "High" if rec["status"] == "pending" else "Done",
                       "status": "Awaiting admin approval" if rec["status"] == "pending" else "Executed",
                       "title": f"{best['action']}: {device} in {room['name']}",
                       "body": (f"{device} in {room['name']} drew power after scheduled use with the room empty. "
                                f"Action: {best['action'].lower()} until {rec['horizon'][11:16]} IST. Estimated saving "
                                f"{best['saving']:.1f} kWh (₹{best['saving'] * config.TARIFF_INR_PER_KWH:.2f}). Keep on: "
                                + ", ".join(d["label"] for d in room["equipment"] if d["essential"]) + ".")})
    causes = waste_by_cause(db, run, now)
    for r in causes["rooms"]:
        cause, kwh = max(r["causes"].items(), key=lambda kv: kv[1])
        if kwh >= 1.0:
            orders.append({"id": "WO-" + r["room"].upper().replace("-", "")[:6] + "-" + cause[:3].upper(), "room": r["name"],
                           "priority": "Medium", "status": "Suggested",
                           "title": f"Fix recurring waste in {r['name']}: {CAUSES[cause].lower()}",
                           "body": (f"{kwh:.1f} kWh (₹{kwh * config.TARIFF_INR_PER_KWH:.0f}) above idle in the last 7 days, mostly "
                                    f"{CAUSES[cause].lower()}. Suggested fix: " + {
                                        "after_hours": "add an end-of-day switch-off check to the last class's checklist or a timer on the circuit.",
                                        "before_class": "switch on no earlier than 15 minutes before the first class.",
                                        "empty_class": "confirm cancelled classes with the department and switch off empty rooms.",
                                        "non_teaching_day": "isolate non-essential circuits on weekends and holidays."}[cause])})
    return {"items": orders, "note": "Drafted from recorded evidence with fixed templates. Nothing is sent; a person reviews each one."}


BRICK = "https://brickschema.org/schema/Brick#"


def brick_model():
    """The demo campus as a Brick Schema graph (JSON-LD), so the same model can describe another campus."""
    site = {"@id": "urn:wattwise:bmsit", "@type": "brick:Site", "rdfs:label": "BMSIT&M (demo floor)"}
    building = {"@id": "urn:wattwise:bmsit:building", "@type": "brick:Building", "brick:isPartOf": {"@id": site["@id"]}}
    graph = [site, building]
    kinds = {"Computing": "brick:Electrical_Equipment", "Lighting & HVAC": "brick:Lighting_Equipment",
             "AV": "brick:Equipment", "Network": "brick:Equipment", "Room services": "brick:Equipment"}
    for key, room in ROOMS.items():
        rid = f"urn:wattwise:room:{key}"
        rtype = "brick:Server_Room" if key == "server-c" else "brick:Laboratory" if "lab" in room["type"].lower() else "brick:Classroom"
        graph.append({"@id": rid, "@type": rtype, "rdfs:label": room["name"], "brick:isPartOf": {"@id": building["@id"]}})
        meter = f"{rid}:meter"
        graph.append({"@id": meter, "@type": "brick:Electrical_Meter", "brick:meters": {"@id": rid},
                      "brick:hasPoint": [{"@id": f"{meter}:power"}]})
        graph.append({"@id": f"{meter}:power", "@type": "brick:Active_Power_Sensor", "brick:hasUnit": {"@id": "unit:KiloW"},
                      "rdfs:comment": "15-minute average kW, posted to /api/ingest/readings"})
        graph.append({"@id": f"{rid}:occupancy", "@type": "brick:Occupancy_Count_Sensor", "brick:isPointOf": {"@id": rid},
                      "rdfs:comment": "Aggregate head count only; no identities"})
        for d in room["equipment"]:
            graph.append({"@id": f"{rid}:equipment:{d['id']}", "@type": kinds.get(d["category"], "brick:Equipment"),
                          "rdfs:label": d["label"], "brick:hasLocation": {"@id": rid},
                          "wattwise:ratedKW": d["kw"], "wattwise:essential": d["essential"],
                          "wattwise:permittedActions": d["permitted"]})
    return {"@context": {"brick": BRICK, "rdfs": "http://www.w3.org/2000/01/rdf-schema#", "unit": "http://qudt.org/vocab/unit/",
                         "wattwise": "urn:wattwise:vocab#"}, "@graph": graph}
