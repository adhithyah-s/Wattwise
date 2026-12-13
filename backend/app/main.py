import asyncio
import json
import logging
import os
import threading
import time
from contextlib import asynccontextmanager
from datetime import date, datetime, timedelta
from typing import Literal, Optional

from fastapi import FastAPI, HTTPException, Query, Request, Response
from fastapi.responses import JSONResponse
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import ask as asker, real_meter, tod
from . import actions, auth, campus_plan, college, config, consolidation, demo_sessions, forecasting, ingestion, insights, planner
from .agent import explain
from .live import weather, weather_worker
from .accounts import router as accounts_router
from .companion import router as companion_router
from . import forecast_jobs, oidc, prospective, report_store
from fastapi import Depends
from .auth import Admin
from .detection import evidence, return_history, scan
from .simulator import ROOMS, STEP, at_minute, new_run, sample, scheduled, sessions, state, forecast_temperature
from .storage import ROOT, SCHEMA, transaction

SIMULATED = "Simulated"


def reset(db):
    run = new_run(db)
    now = datetime.fromisoformat(db.execute("SELECT clock FROM runs WHERE id=?", (run,)).fetchone()[0])
    forecasting.save(db,run,now)
    return {"run":run,"clock":now.isoformat()}


@asynccontextmanager
async def lifespan(app):
    if os.getenv("WATTWISE_HOSTED") == "1":
        if "WATTWISE_POSTGRES_DSN" in os.environ:
            raise RuntimeError("Hosted mode and PostgreSQL cannot run together.")
        yield
        return
    with transaction(True) as db:
        for ddl in SCHEMA.split(";"):
            if ddl.strip():
                db.execute(ddl)
        ingestion.redact_legacy(db)
        report_store.initialize(db)
        demo_sessions.seed(db)
    # Train the forecast models in the background so the first page does not wait about 10 seconds.
    threading.Thread(target=forecasting.warm_up, daemon=True).start()
    worker = asyncio.create_task(weather_worker())
    stop = asyncio.Event()
    peak_worker = asyncio.create_task(forecast_jobs.worker(stop))
    trial_worker = asyncio.create_task(prospective.worker(stop))
    try:
        yield
    finally:
        stop.set()
        worker.cancel()
        await asyncio.gather(worker, peak_worker, trial_worker, return_exceptions=True)
        if "WATTWISE_POSTGRES_DSN" in os.environ:
            from .postgres import close
            close()


app = FastAPI(title="WattWise", version="2.0", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)


app.include_router(accounts_router)
app.include_router(oidc.router)
app.include_router(companion_router)

SECURITY_HEADERS = {
    "Content-Security-Policy": ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
                                "connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'; object-src 'none'"),
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=(self), interest-cohort=()",
    "Cross-Origin-Opener-Policy": "same-origin",
}


READ_LIMIT = int(os.getenv("WATTWISE_READ_LIMIT_PER_MINUTE", "600"))
_reads = {}


def _read_limited(request):
    """Basic read rate limit per client (sliding one-minute window), so the API cannot be scraped quickly.
    In memory per instance: logins have a separate database-backed throttle."""
    if request.method != "GET" or not request.url.path.startswith("/api/"):
        return False
    client = (request.headers.get("x-forwarded-for") or (request.client.host if request.client else "?")).split(",")[0].strip()
    now = time.monotonic()
    hits = [t for t in _reads.get(client, ()) if now - t < 60]
    hits.append(now)
    _reads[client] = hits
    if len(_reads) > 10_000:
        _reads.clear()
    return len(hits) > READ_LIMIT


@app.middleware("http")
async def security_headers(request: Request, call_next):
    if _read_limited(request):
        response = JSONResponse({"detail": "Too many requests. Wait a minute and try again."}, status_code=429)
        for key, value in SECURITY_HEADERS.items():
            response.headers.setdefault(key, value)
        return response
    try:
        response = await call_next(request)
    except Exception:
        logging.getLogger(__name__).exception("Request failed at %s", request.url.path)
        raise
    for key, value in SECURITY_HEADERS.items():
        response.headers.setdefault(key, value)
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    if auth.secure_cookie(request):
        response.headers["Strict-Transport-Security"] = "max-age=31536000"
    return response


class Login(BaseModel):
    campus_id: str = Field(max_length=64)
    password: str = Field(max_length=256)


class ClockCommand(BaseModel):
    run: str
    clock: datetime


class OccupancyCommand(ClockCommand):
    room: str
    occupants: int = Field(ge=0)


class Decision(BaseModel):
    decision: Literal["approve","reject"]


# ---------------------------------------------------------------- authentication

@app.post("/api/auth/login")
def sign_in(body: Login, request: Request, response: Response):
    return auth.login(body.campus_id, body.password, response, request.client.host if request.client else "local", request)


@app.post("/api/auth/logout")
def sign_out(request: Request, response: Response):
    return auth.logout(request, response)


@app.get("/api/auth/session")
def session(admin=Depends(auth.require_account)):
    return {k: v for k, v in admin.items() if k != "token"}


# ---------------------------------------------------------------- shared helpers

def check_clock(db, cmd, admin):
    run = demo_sessions.current(db, admin)
    if run["id"] != cmd.run or run["clock"] != cmd.clock.isoformat():
        raise HTTPException(409,"The simulation was changed in another window or by another user. The clock above is now up to date: try again.")
    return cmd.run,cmd.clock


def iso(t):
    return t.isoformat()


def freshness(reading, now):
    if not reading:
        return {"fresh": False, "label": "No reading", "age_minutes": None}
    age = int((now - datetime.fromisoformat(reading["time"])).total_seconds() // 60)
    ok = age == 0 and reading["quality"] == "complete" and reading["kw"] is not None
    label = "Fresh" if ok else ("Missing value" if reading["kw"] is None else f"Stale ({age} min old)")
    return {"fresh": ok, "label": label, "age_minutes": age, "time": reading["time"], "quality": reading["quality"]}


def waste_flag(room, reading, occupants, equipment, now, rec, fresh):
    if not reading or reading["kw"] is None:
        return None
    interval_start = now - STEP
    spans = sessions(room["id"], interval_start.date())
    minute = interval_start.hour * 60 + interval_start.minute
    after_last = not spans or minute >= spans[-1][1]
    flexible = sum(d["current_kw"] for d in equipment if not d["essential"])
    excess = reading["kw"] - room["idle_kw"]
    if scheduled(room, interval_start) or occupants or excess <= 0.05 or flexible <= 0 or not after_last:
        return None
    prior = None
    if spans:
        prior = at_minute(now, spans[-1][1]).isoformat()
    if rec:
        stage = "Actionable: approval pending"
    elif any("shutdown" in d["permitted"] for d in equipment if not d["essential"] and d["current_kw"] > 0):
        stage = "Suspected: waiting for a second qualifying empty interval"
    else:
        stage = "Monitor only: no shutdown permission configured for this equipment"
    return {"room": room["id"], "room_name": room["name"], "stage": stage, "actionable": bool(rec),
            "evidence": {"scheduled_use": [f"{s // 60:02d}:{s % 60:02d}–{e // 60:02d}:{e % 60:02d}" for s, e in spans] or ["No scheduled use today"],
                         "schedule_source": "Verified BMSIT&M timetable" if room.get("timetable_room") else "Demo scenario schedule (simulated)",
                         "last_scheduled_end": prior, "occupancy": occupants, "occupancy_source": SIMULATED,
                         "meter_kw": reading["kw"], "expected_idle_kw": room["idle_kw"], "excess_kw": round(excess, 3),
                         "excess_kwh_per_interval": round(excess * 0.25, 3), "reading_time": reading["time"],
                         "freshness": fresh["label"]}}


def room_data(db, run, key, now):
    if key not in ROOMS:
        raise HTTPException(404,"Room not found")
    room = ROOMS[key]
    n, equipment = state(db,run,key,now)
    rec = db.execute("SELECT * FROM recommendations WHERE run=? AND room=? AND status='pending'",(run,key)).fetchone()
    row = db.execute("SELECT * FROM simulation_readings WHERE run=? AND room=? ORDER BY time DESC LIMIT 1",(run,key)).fetchone()
    reading = dict(row) if row else None
    fresh = freshness(reading, now)
    flag = waste_flag(room, reading, n, equipment, now, rec, fresh)
    review = None
    if flag and not rec:
        prior = db.execute("""SELECT status FROM recommendations WHERE run=? AND room=? AND horizon>?
                              AND status IN ('deferred','rejected','kept','blocked','executed')
                              ORDER BY issued DESC LIMIT 1""", (run,key,iso(now))).fetchone()
        if prior:
            review, flag["stage"] = {
                "deferred": ("Deferred", "Approved for the next interval, subject to a fresh check."),
                "rejected": ("Rejected", "Shutdown rejected. The original schedule remains in effect."),
                "kept": ("Kept running", "The approved plan keeps the equipment running."),
                "blocked": ("Blocked", "Shutdown blocked at the last check."),
                "executed": ("Executed", "Shutdown recorded. Monitoring remaining demand."),
            }[prior["status"]]
        elif evidence(db, run, key, now):
            review, flag["stage"] = "Kept running", "No beneficial shutdown plan remains in this window."
        elif not fresh["fresh"]:
            flag["stage"] = "Waiting for a complete, current meter reading."
    if not fresh["fresh"]:
        status = 'Check meter'
    elif rec:
        status = "Review needed"
    elif review:
        status = review
    elif all(d["essential"] for d in equipment):
        status = "Protected"
    elif n > 0 and not scheduled(room,now - STEP):
        status = "After-hours occupancy"
    elif flag:
        status = "Waste suspected"
    elif not n and scheduled(room, now - STEP):
        # People are counted for the interval starting now; power is the interval that just ended with a class.
        status = "Class just ended"
    else:
        status = "Occupied" if n else "Unoccupied"
    if flag:
        flag["status"] = status
    today = sessions(key, now.date())
    classes = college.classes_in_room(room["timetable_room"], now.date()) if room.get("timetable_room") else []
    return {"id":key,"name":room["name"],"type":room["type"],"occupants":n,"equipment":equipment,
            "reading":reading,"kw":reading["kw"] if reading else None,"status":status,"idle_kw":room["idle_kw"],
            "freshness":fresh,"flag":flag,"source":"timetable" if room.get("timetable_room") else "scenario",
            "scenario":room.get("scenario"),"timetable_room":room.get("timetable_room"),
            "schedule":[at_minute(now,m).isoformat() for m in today[0]] if today else [],
            "sessions":[[at_minute(now,s).isoformat(),at_minute(now,e).isoformat()] for s,e in today],
            "classes":classes,
            "recommendation":explain(rec) if rec else None}


def campus_series(db, run, now, keys):
    """Past 24 h actual vs reconstructed estimates, then the issued forecast and weekly baseline."""
    past = [now - STEP * n for n in range(95, -1, -1)]
    future = [now + STEP * n for n in range(1, 97)]
    issued = json.loads(db.execute("SELECT series FROM forecasts WHERE run=? AND issue=?", (run, iso(now))).fetchone()[0])
    points = [{"time": iso(t), "actual": 0.0, "predicted": 0.0, "baseline": 0.0, "kind": "past"} for t in past]
    points += [{"time": iso(t), "actual": None, "predicted": 0.0, "baseline": 0.0, "kind": "forecast"} for t in future]
    single = len(keys) == 1
    for key in keys:
        actual = {r[0]: r[1] for r in db.execute("SELECT time,kw FROM simulation_readings WHERE run=? AND room=? AND time>=? AND time<=?",
                                                  (run, key, iso(past[0]), iso(now)))}
        predicted, lags, _ = forecasting.predict(db, run, key, past)
        for i, t in enumerate(past):
            p = points[i]
            p["actual"] = None if p["actual"] is None or actual.get(iso(t)) is None else p["actual"] + actual[iso(t)]
            p["predicted"] += predicted[i]
            p["baseline"] = None if p["baseline"] is None or lags[i] is None else p["baseline"] + lags[i]
        for i, f in enumerate(issued[key]):
            p = points[96 + i]
            p["predicted"] += f["kw"]
            if single and f.get("lo_kw") is not None:
                p["lo"], p["hi"] = f["lo_kw"], f["hi_kw"]
            p["baseline"] = None if p["baseline"] is None or f["baseline_kw"] is None else p["baseline"] + f["baseline_kw"]
    for p in points:
        for k in ("actual", "predicted", "baseline"):
            if p[k] is not None:
                p[k] = round(p[k], 3)
    return points


def energy_between(db, run, key, start, end):
    row = db.execute("SELECT COALESCE(SUM(kw),0)*0.25, COUNT(*), COUNT(kw) FROM simulation_readings WHERE run=? AND room=? AND time>? AND time<=?",
                     (run, key, iso(start), iso(end))).fetchone()
    return round(row[0], 3) if row[1] == row[2] else None


def upcoming_classes(now, limit=12):
    day = now.date()
    for offset in range(0, 10):
        d = day + timedelta(days=offset)
        ctx = college.day_context(d)
        if not ctx["instructional"]:
            continue
        minute = now.hour * 60 + now.minute if offset == 0 else -1
        rows = [r for r in college.timetable() if r["weekday"] == d.weekday() and r["effective_from"] <= d.isoformat()
                and r["start_min"] >= minute and r["kind"] != "activity"]
        if rows:
            rows.sort(key=lambda r: (r["start_min"], r["department"], r["section"]))
            return {"date": d.isoformat(), "calendar": ctx, "classes": rows[:limit], "total": len(rows)}
    return {"date": None, "calendar": None, "classes": [], "total": 0,
            "message": "No verified timetable entries in the next 10 days."}


def calendar_window(now, days=21):
    events = [e for e in college.calendar()["events"]
              if e["end"] >= now.date().isoformat() and e["start"] <= (now.date() + timedelta(days=days)).isoformat()]
    return events


def avoidable_history(db, run, keys, now):
    """Average avoidable kWh per room-day in the simulated history: load above idle while the room
    was empty after its last scheduled session (or its scenario schedule) ended."""
    from .simulator import ROOMS as R, sessions as S
    total = days = 0.0
    for key in keys:
        room = R[key]
        rows = db.execute("SELECT time,kw,occupants FROM simulation_readings WHERE run=? AND room=? AND time<?",
                          (run, key, iso(at_minute(now, 0)))).fetchall()
        per_day = {}
        for t, kw_, occ in rows:
            ts = datetime.fromisoformat(t) - STEP
            spans = S(key, ts.date())
            if not spans or kw_ is None:
                continue
            per_day.setdefault(ts.date(), 0.0)
            m = ts.hour * 60 + ts.minute
            if m >= spans[-1][1] and not occ:
                per_day[ts.date()] += max(0.0, kw_ - room["idle_kw"]) * 0.25
        total += sum(per_day.values())
        days += len(per_day)
    return (total / days if days else 0.0), int(days)


_EXTRAPOLATION = {}


def campus_extrapolation(db, run, now):
    cached = _EXTRAPOLATION.get(run)
    if cached is None:
        cached = _campus_extrapolation(db, run, now)
        if len(_EXTRAPOLATION) >= 32:
            _EXTRAPOLATION.clear()
        _EXTRAPOLATION[run] = cached
    return cached


def _campus_extrapolation(db, run, now):
    term = college.calendar()["term"]
    d, teaching = date.fromisoformat(term["start"]), 0
    while d.isoformat() <= term["last_working_day"]:
        teaching += d.weekday() < 5 and college.day_context(d)["instructional"]
        d += timedelta(days=1)
    per_year = teaching * 2
    lab, lab_days = avoidable_history(db, run, ["lab-a"], now)
    room, room_days = avoidable_history(db, run, ["lab-cr-202", "eab-206", "eee-402"], now)
    lab_kwh = lab * config.CAMPUS_SIMILAR_LABS * per_year
    room_kwh = room * config.CAMPUS_SIMILAR_CLASSROOMS * per_year
    return {"teaching_days_per_semester": teaching, "teaching_days_per_year": per_year,
            "basis": "simulated", "verified": False,
            "lab": {"avoidable_kwh_per_room_day": lab, "observed_room_days": lab_days,
                    "similar_rooms": config.CAMPUS_SIMILAR_LABS, **config.impact(lab_kwh)},
            "classroom": {"avoidable_kwh_per_room_day": room, "observed_room_days": room_days,
                          "similar_rooms": config.CAMPUS_SIMILAR_CLASSROOMS, **config.impact(room_kwh)},
            "total": config.impact(lab_kwh + room_kwh),
            "assumptions": [
                f"Teaching weekdays per semester counted from the verified B.E. V semester calendar ({teaching}); a year is assumed to have two such semesters.",
                "Avoidable energy per room-day is measured on the simulated history: load above idle while the room was empty after its last scheduled session.",
                f"Campus has {config.CAMPUS_SIMILAR_LABS:.0f} labs similar to Computer Lab A and {config.CAMPUS_SIMILAR_CLASSROOMS:.0f} classrooms similar to the timetable rooms (assumed; set WATTWISE_CAMPUS_SIMILAR_*).",
                "Timetable rooms allow lights, fans, projectors and lab workstations to be switched off once the room is empty; Classroom B stays monitor-only to show a protected case.",
                config.SOURCES["tariff"], config.SOURCES["emission"]]}


def estimates(db, run):
    rows = db.execute("SELECT r.plans,r.status FROM recommendations r WHERE r.run=? AND r.status IN ('executed','deferred','pending')", (run,)).fetchall()
    totals = {"approved": 0, "pending": 0}
    for row in rows:
        plan = planner.selected_plan(json.loads(row["plans"]))
        if plan:
            totals["pending" if row["status"] == "pending" else "approved"] += plan["saving"]
    return round(totals["approved"], 3), round(totals["pending"], 3)


# ---------------------------------------------------------------- dashboard

@app.get("/api/overview/weather")
def overview_weather(admin=Admin):
    payload, failed = weather("13.13390,77.56800")
    return {"location": "BMS Institute of Technology and Management · Yelahanka, Bengaluru", "current": payload.get("current"), "failed": failed}


@app.get("/api/overview")
def overview(admin=Admin):
    with transaction() as db:
        return _overview_data(db, demo_sessions.current(db, admin))


def _overview_data(db, row):
    if True:
        run,clock = row["id"],row["clock"]
        now = datetime.fromisoformat(clock)
        rooms = [room_data(db,run,k,now) for k in ROOMS]
        midnight = at_minute(now,0)
        energy = db.execute("""SELECT CASE WHEN COUNT(*) = COUNT(kw) THEN COALESCE(SUM(kw)*0.25,0) END FROM simulation_readings WHERE run=? AND time>? AND time<=?""",
                            (run,iso(midnight),clock)).fetchone()[0]
        series = db.execute("SELECT series FROM forecasts WHERE run=? AND issue=?", (run,clock)).fetchone()[0]
        saved = db.execute("SELECT SUM(reference_kwh-actual_kwh) FROM savings WHERE run=?", (run,)).fetchone()[0]
        estimated, pending = estimates(db, run)
        week = timedelta(days=7)
        room_energy = [{"room": r["id"], "name": r["name"], "today_kwh": energy_between(db, run, r["id"], midnight, now),
                        "last_week_kwh": energy_between(db, run, r["id"], midnight - week, now - week)} for r in rooms]
        categories = {}
        for r in rooms:
            for d in r["equipment"]:
                categories.setdefault(d["category"], {}).setdefault(r["id"], 0)
                categories[d["category"]][r["id"]] += d["current_kw"]
        return {"run":run,"clock":clock,"timezone":"Asia/Kolkata","clock_label":"Simulation clock",
                "rooms":rooms,"demand_kw":round(sum(r["kw"] for r in rooms),3) if all(r["kw"] is not None for r in rooms) else None,
                "energy_today_kwh":round(energy,3) if energy is not None else None,"saved_kwh":round(saved or 0,3),
                "estimated_kwh":estimated,"pending_estimate_kwh":pending,
                "estimated":config.impact(estimated),"saved":config.impact(saved or 0),"pending_estimate":config.impact(pending),
                "energy_today":config.impact(energy),"factors":config.factors(),
                "extrapolation":campus_extrapolation(db, run, now),
                "flags":[r["flag"] for r in rooms if r["flag"]],
                "forecast":json.loads(series),"series":campus_series(db, run, now, list(ROOMS)),
                "room_energy":room_energy,"equipment_kw":categories,
                "upcoming":upcoming_classes(now),"calendar_today":college.day_context(now.date()),
                "calendar_events":calendar_window(now),
                "evaluation":forecasting.train()[1],"data_labels":{"meters":SIMULATED,"occupancy":SIMULATED,"weather":SIMULATED,
                "savings":SIMULATED,"timetable":"Verified (BMSIT&M published PDF)","calendar":"Verified (BMSIT&M published PDF)"}}


@app.get("/api/rooms/{key}")
def room_detail(key: str, admin=Admin):
    with transaction() as db:
        run = demo_sessions.current(db, admin)
        now = datetime.fromisoformat(run["clock"])
        room = room_data(db,run["id"],key,now)
        room["history"] = [dict(r) for r in db.execute(
            "SELECT time,kw,occupants,quality,temperature FROM simulation_readings WHERE run=? AND room=? ORDER BY time DESC LIMIT 96",
            (run["id"],key))][::-1]
        room["series"] = campus_series(db, run["id"], now, [key])
        return room


# ---------------------------------------------------------------- forecasting

@app.get("/api/forecasting")
def forecast_view(room: str = "all", admin=Admin):
    with transaction() as db:
        row = demo_sessions.current(db, admin)
        run, now = row["id"], datetime.fromisoformat(row["clock"])
        keys = list(ROOMS) if room == "all" else [room]
        if any(k not in ROOMS for k in keys):
            raise HTTPException(404, "Room not found")
        issued = json.loads(db.execute("SELECT series FROM forecasts WHERE run=? AND issue=?", (run, iso(now))).fetchone()[0])
        _, evaluation = forecasting.train()
        target_days = sorted({datetime.fromisoformat(p["time"]).date() for p in issued[keys[0]]})
        rooms = []
        for key in ROOMS:
            series = issued[key]
            rooms.append({"id": key, "name": ROOMS[key]["name"], "source": "timetable" if ROOMS[key].get("timetable_room") else "scenario",
                          "forecast_kwh": round(sum(p["kw"] for p in series) * 0.25, 3),
                          "baseline_kwh": round(sum(p["baseline_kw"] or 0 for p in series) * 0.25, 3),
                          "peak_kw": max(p["kw"] for p in series),
                          "scheduled_intervals": sum(scheduled(ROOMS[key], datetime.fromisoformat(p["time"]) - STEP) for p in series),
                          "waste": {**forecasting.predicted_waste(ROOMS[key], series),
                                    "impact": config.impact(forecasting.predicted_waste(ROOMS[key], series)["kwh"])},
                          "mae": evaluation["rooms"][key]})
        totals = [sum(issued[k][i]["kw"] for k in ROOMS) for i in range(len(issued[keys[0]]))]
        peak_i = max(range(len(totals)), key=totals.__getitem__)
        band = evaluation.get("campus_residual") or {"q10_kw": 0.0, "q90_kw": 0.0}
        peak = {"kw": round(totals[peak_i], 2), "time": issued[keys[0]][peak_i]["time"],
                "lo_kw": round(max(0, totals[peak_i] + band["q10_kw"]), 2), "hi_kw": round(totals[peak_i] + band["q90_kw"], 2),
                "kva": round(totals[peak_i] / config.POWER_FACTOR, 2),
                "method": "Campus total of the room forecasts. Range = 10th to 90th percentile of campus-total errors in the held-out week."}
        temps = [forecast_temperature(datetime.fromisoformat(p["time"]) - STEP) for p in issued[keys[0]]]
        return {"run": run, "issued": iso(now), "model": forecasting.VERSION, "evaluation": evaluation, "peak": peak,
                "horizon": {"from": issued[keys[0]][0]["time"], "to": issued[keys[0]][-1]["time"], "intervals": len(issued[keys[0]])},
                "room": room, "series": campus_series(db, run, now, keys), "rooms": rooms,
                "per_room": {k: issued[k] for k in keys},
                "contributions": None if room == "all" else forecasting.contributions(db, run, room, now),
                "contributions_all": None if room != "all" else {k: forecasting.contributions(db, run, k, now) for k in ROOMS},
                "calendar": [college.day_context(d) for d in target_days],
                "weather": {"min_c": min(temps), "max_c": max(temps), "label": "Simulated temperature forecast"},
                "inputs": [{"name": "Timetable", "detail": "Scheduled class intervals from the verified BMSIT&M timetable (timetable rooms) or the demo scenario schedule (demo rooms)."},
                           {"name": "Academic calendar", "detail": "Weekday, instructional day (term dates and holidays) and assessment days from the verified B.E. V semester calendar."},
                           {"name": "Weather", "detail": "Temperature forecast available at issue time (simulated). Observed weather is never an input."},
                           {"name": "Past load", "detail": "Observed load in the same room at the same time one week earlier."}],
                "guardrail": "No future observed data is used: occupancy and measured weather after the issue time are excluded."}


# ---------------------------------------------------------------- optimization

@app.get("/api/optimization")
def optimization(admin=Admin):
    with transaction() as db:
        row = demo_sessions.current(db, admin)
        run, now = row["id"], datetime.fromisoformat(row["clock"])
        pending = []
        for rec in db.execute("SELECT * FROM recommendations WHERE run=? AND status='pending'", (run,)).fetchall():
            data = explain(rec)
            data["room_name"] = ROOMS[rec["room"]]["name"]
            data["revalidation_preview"] = actions.revalidate(db, rec, now)[1]
            pending.append(data)
        cases = []
        for key, room in ROOMS.items():
            current = room_data(db, run, key, now)
            n, equipment = current["occupants"], current["equipment"]
            window_end = at_minute(now, 1440) if key == "server-c" else max(now + timedelta(hours=2), now)
            hours = round((window_end - now).total_seconds() / 3600, 2)
            cases.append({"room": key, "name": room["name"], "occupants": n, "status": current["status"],
                          "stage": current["flag"]["stage"] if current["flag"] else None,
                          "protected": [d["label"] for d in equipment if d["essential"]],
                          "plans": planner.assess(room, equipment, n, hours),
                          "actionable": any(p["room"] == key for p in pending)})
        estimated, pend = estimates(db, run)
        saved = db.execute("SELECT SUM(reference_kwh-actual_kwh) FROM savings WHERE run=?", (run,)).fetchone()[0]
        return {"run": run, "clock": iso(now), "pending": pending, "cases": cases,
                "estimated_kwh": estimated, "pending_estimate_kwh": pend, "measured_kwh": round(saved or 0, 3),
                "estimated": config.impact(estimated), "pending_estimate": config.impact(pend),
                "measured": config.impact(saved or 0), "factors": config.factors(),
                "history": history_rows(db, run)}


@app.get("/api/what-if")
def what_if(room: str = "lab-a", p_return: Optional[float] = Query(None, ge=0, le=0.95),
            tariff: float = Query(config.TARIFF_INR_PER_KWH, ge=1, le=30),
            penalty: float = Query(config.COMFORT_PENALTY_INR, ge=0, le=1000),
            hours: float = Query(2.0, ge=0.5, le=6), labs: int = Query(int(config.CAMPUS_SIMILAR_LABS), ge=0, le=1000),
            classrooms: int = Query(int(config.CAMPUS_SIMILAR_CLASSROOMS), ge=0, le=5000),
            kit_cost: float = Query(config.KIT_COST_INR_PER_ROOM, ge=0, le=100000),
            recovery: float = Query(1, ge=0, le=1), admin=Admin):
    """Read-only what-if: re-run the planner and the campus business case with changed assumptions.
    Nothing is stored and no equipment changes."""
    if room not in ROOMS:
        raise HTTPException(404, "Room not found")
    with transaction() as db:
        row = demo_sessions.current(db, admin)
        run, now = row["id"], datetime.fromisoformat(row["clock"])
        spec = ROOMS[room]
        equipment = [{**d, "current_kw": d["kw"]} for d in spec["equipment"]]
        eligible = [d for d in equipment if not d["essential"] and "shutdown" in d["permitted"]]
        history = return_history(db, run, room, now)
        p = history["p_return"] if p_return is None else p_return
        hours = round(hours * 4) / 4
        excluded = [{"label": d["label"], "reason": "Essential: never switched off" if d["essential"] else "Monitor-only: no shutdown permission"}
                    for d in equipment if d not in eligible]
        plans = None
        if eligible:
            device = {"id": "+".join(d["id"] for d in eligible), "label": ", ".join(d["label"] for d in eligible),
                      "current_kw": sum(d["kw"] for d in eligible)}
            plans = planner.compare(equipment, device, hours, p, tariff=tariff, penalty=penalty)
            for plan in plans:
                plan["impact"] = {**plan["impact"], "inr": round(plan["saving"] * tariff, 2)}
        extra = campus_extrapolation(db, run, now)
        days = extra["teaching_days_per_year"]
        lab_kwh = extra["lab"]["avoidable_kwh_per_room_day"] * labs * days
        room_kwh = extra["classroom"]["avoidable_kwh_per_room_day"] * classrooms * days
        annual_kwh = (lab_kwh + room_kwh) * recovery
        annual_inr = annual_kwh * tariff
        kit_total = kit_cost * (labs + classrooms)
        issued = json.loads(db.execute("SELECT series FROM forecasts WHERE run=? AND issue=?", (run, iso(now))).fetchone()[0])
        demand = peak_demand(issued, tariff)
        return {"run": run, "clock": iso(now), "room": room, "room_name": spec["name"],
                "inputs": {"p_return": round(p, 3), "observed_p_return": round(history["p_return"], 3), "history": history,
                           "tariff": tariff, "penalty": penalty, "hours": hours, "labs": labs, "classrooms": classrooms, "kit_cost": kit_cost, "recovery": recovery},
                "plans": plans, "selected": plans[0]["action"] if plans else "Keep running", "excluded": excluded,
                "campus": {"basis": "simulated", "verified": False, "annual_kwh": round(annual_kwh, 1), "annual_inr": round(annual_inr), "annual_co2_kg": round(annual_kwh * config.EMISSION_KG_PER_KWH),
                           "kit_total_inr": round(kit_total), "payback_months": round(kit_total / (annual_inr / 12), 1) if annual_inr > 0 else None,
                           "teaching_days_per_year": days},
                "demand": demand, "sources": config.SOURCES,
                "note": "What-if only: nothing is saved and no equipment changes. Meter data and savings are simulated."}


@app.get("/api/campus-plan")
def campus_schedule(staff: int = Query(1, ge=1, le=10), tariff: float = Query(config.TARIFF_INR_PER_KWH, ge=1, le=30),
                    penalty: float = Query(config.COMFORT_PENALTY_INR, ge=0, le=1000),
                    tod_surcharge: float = Query(0.0, ge=0, le=1), admin=Admin):
    """Campus-wide switch-off schedule from the OR-Tools model. Read-only."""
    with transaction() as db:
        row = demo_sessions.current(db, admin)
        return campus_plan.plan(db, row["id"], datetime.fromisoformat(row["clock"]), staff, tariff, penalty, tod_surcharge)


_CONSOLIDATION = {}


@app.get("/api/consolidation")
def timetable_consolidation(admin=Admin):
    """Proposal: pack lectures into fewer rooms per block and day so whole rooms stay off. Read-only."""
    with transaction() as db:
        row = demo_sessions.current(db, admin)
        run, now = row["id"], datetime.fromisoformat(row["clock"])
        result = _CONSOLIDATION.get(run)
        if result is None:
            w = insights.waste_by_cause(db, run, now, days=7)
            rooms = [r for r in w["rooms"] if ROOMS[r["room"]].get("timetable_room") and r["room"] != "cvr-411c"]
            overhead = sum(r["causes"]["before_class"] + r["causes"]["after_hours"] for r in rooms) / (5 * len(rooms)) if rooms else 0.0
            result = consolidation.plan(overhead)
            _CONSOLIDATION.clear()
            _CONSOLIDATION[run] = result
        return result


_INSIGHTS = {}


@app.get("/api/insights")
def insights_view(admin=Admin):
    with transaction() as db:
        row = demo_sessions.current(db, admin)
        run, now = row["id"], datetime.fromisoformat(row["clock"])
        key = (run, iso(now), db.execute("SELECT COUNT(*) FROM events WHERE run=?", (run,)).fetchone()[0])
        result = _INSIGHTS.get(key)
        if result is None:
            result = {"run": run, "clock": iso(now), "waste": insights.waste_by_cause(db, run, now),
                              "anomalies": insights.anomalies(db, run, now), "heatmap": insights.heatmap(db, run, now),
                              "work_orders": insights.work_orders(db, run, now)}
            _INSIGHTS.clear()
            _INSIGHTS[key] = result
        return result


@app.get("/api/brick")
def brick(admin=Admin):
    """The demo campus as a Brick Schema model (JSON-LD)."""
    return JSONResponse(insights.brick_model(), media_type="application/ld+json",
                        headers={"Content-Disposition": "attachment; filename=wattwise-brick.jsonld"})


def peak_demand(issued, tariff):
    """Next-24 h campus peak from the issued forecast, and the peak if every predicted waste interval were switched off."""
    times = [p["time"] for p in next(iter(issued.values()))]
    total = [sum(issued[k][i]["kw"] for k in issued) for i in range(len(times))]
    trimmed = list(total)
    for key, series in issued.items():
        room = ROOMS[key]
        for i, p in enumerate(series):
            t = datetime.fromisoformat(p["time"])
            if p["kw"] - room["idle_kw"] > 0.15 and not scheduled(room, t - STEP) and not all(d["essential"] for d in room["equipment"]):
                trimmed[i] -= p["kw"] - room["idle_kw"]
    peak, peak_after = max(total), max(trimmed)
    pf, rate = config.POWER_FACTOR, config.DEMAND_CHARGE_INR_PER_KVA_MONTH
    return {"peak_kw": round(peak, 2), "peak_time": times[total.index(peak)], "peak_kva": round(peak / pf, 2),
            "peak_after_kw": round(peak_after, 2), "peak_after_time": times[trimmed.index(peak_after)],
            "demand_charge_inr_month": round(peak / pf * rate), "demand_charge_after_inr_month": round(peak_after / pf * rate),
            "power_factor": pf, "rate_inr_per_kva_month": rate,
            "finding": ("Removing predicted after-hours waste lowers the peak." if peak_after < peak - 0.05 else
                        "After-hours waste does not set the peak: the peak falls during classes, so these switch-offs save "
                        "energy charges but not the maximum-demand charge. Peak shaving needs load shifting within class hours.")}


def recommendation(db, rid, admin):
    rec = db.execute("SELECT * FROM recommendations WHERE run=? AND id=?", (demo_sessions.current(db, admin)["id"],rid)).fetchone()
    if not rec:
        raise HTTPException(404,"Recommendation not found in this run")
    return rec


def with_tod(data):
    """Value each plan's saving at the time-of-day tariff and hourly carbon, spread evenly over its horizon."""
    try:
        start, end = datetime.fromisoformat(data["issued"]), datetime.fromisoformat(data["horizon"])
    except (KeyError, TypeError, ValueError):
        return data
    slots = []
    t = start
    while t < end:
        slots.append(t)
        t += STEP
    for plan in data.get("plans", []):
        saving = plan.get("saving") or 0
        if slots and saving:
            plan["tod"] = tod.interval_value([(s, saving / len(slots)) for s in slots])
            plan["tod"]["band"] = tod.band(slots[0])
    return data


@app.get("/api/recommendations/{rid}")
def get_recommendation(rid: str, admin=Admin):
    with transaction() as db:
        return with_tod(explain(recommendation(db,rid,admin)))


@app.get("/api/tod")
def tod_profile(admin=Admin):
    return tod.profile()


@app.get("/api/real-meter")
def real_meter_view(admin=Admin):
    """The one real meter: replayed UNICON readings ingested up to the simulation clock, forecast, flag and plan."""
    with transaction() as db:
        row = demo_sessions.current(db, admin)
        return real_meter.view(db, datetime.fromisoformat(row["clock"]))


@app.get("/api/ask")
def ask_view(q: str = Query("", max_length=200), admin=Admin):
    """Read-only question layer: fixed patterns over stored numbers. No language model."""
    with transaction() as db:
        row = demo_sessions.current(db, admin)
        run, now = row["id"], datetime.fromisoformat(row["clock"])
        cache = {}

        def once(key, fn):
            return lambda: cache[key] if key in cache else cache.setdefault(key, fn())

        def peak():
            issued = json.loads(db.execute("SELECT series FROM forecasts WHERE run=? AND issue=?", (run, iso(now))).fetchone()[0])
            return peak_demand(issued, config.TARIFF_INR_PER_KWH)

        ctx = {"overview": once("o", lambda: _overview_data(db, row)),
               "insights": once("i", lambda: {"waste": insights.waste_by_cause(db, run, now)}),
               "optimization": once("p", lambda: {"pending": [dict(explain(r), room_name=ROOMS[r["room"]]["name"]) for r in db.execute(
                   "SELECT * FROM recommendations WHERE run=? AND status='pending'", (run,)).fetchall()]}),
               "evaluation": once("e", lambda: forecasting.train()[1]),
               "peak": once("k", peak),
               "real": once("r", lambda: real_meter.view(db, now))}
        result = asker.answer(q, ctx)
        result["question"] = q
        return result


@app.post("/api/recommendations/{rid}/decision")
def decide(rid: str, cmd: Decision, admin=Admin):
    with transaction(True) as db:
        return actions.decide(db,recommendation(db,rid,admin),datetime.fromisoformat(demo_sessions.current(db, admin)["clock"]),cmd.decision,
                              admin["campus_id"])


def history_rows(db, run):
    events = []
    for event in db.execute("""SELECT e.*,r.room,r.equipment,r.plans,r.horizon,d.approved_at,d.execute_at,
                                      d.actor AS approved_by FROM events e JOIN recommendations r
                               ON e.recommendation=r.id LEFT JOIN deferred_actions d ON d.recommendation=r.id
                               WHERE e.run=? ORDER BY e.time DESC, e.rowid DESC""",(run,)):
        intervals = [dict(r) for r in db.execute("SELECT * FROM savings WHERE recommendation=? ORDER BY time",
                                                (event["recommendation"],))]
        for i in intervals:
            i["saved_kwh"] = round(i["reference_kwh"] - i["actual_kwh"], 3)
            i["saved_inr"] = config.impact(i["saved_kwh"])["inr"]
            i["saved_co2_kg"] = config.impact(i["saved_kwh"])["co2_kg"]
        data = {k: event[k] for k in event.keys() if k not in ("plans", "horizon")}
        plan = planner.selected_plan(json.loads(event["plans"]))
        data["selected_action"] = plan["action"] if plan else "No valid selection"
        saving = plan["saving"] if plan else 0
        data["executed_at"] = event["time"] if event["outcome"] == "executed" else None
        if event["decision"] == "approve" and not data["approved_at"] and event["outcome"] in ("executed", "kept"):
            data.update(approved_at=event["time"], approved_by=event["actor"])
        # Savings are measured for each interval up to the recommendation's horizon.
        expected = max(0, int((datetime.fromisoformat(event["horizon"]) - datetime.fromisoformat(event["time"])) // STEP))
        if event["outcome"] != "executed":
            expected = 0
        events.append({**data, "room_name": ROOMS[event["room"]]["name"], "intervals":intervals, "expected_intervals": expected,
                       "estimated_kwh": saving,
                       "saved_kwh":round(sum(r["reference_kwh"]-r["actual_kwh"] for r in intervals),3),
                       "saved":config.impact(sum(r["reference_kwh"]-r["actual_kwh"] for r in intervals)),
                       "estimated":config.impact(saving)})
    return events


@app.get("/api/actions")
def history(admin=Admin):
    with transaction() as db:
        return history_rows(db, demo_sessions.current(db, admin)["id"])


# ---------------------------------------------------------------- college records

@app.get("/api/college/timetable")
def timetable(department: Optional[str] = None, semester: Optional[int] = None, section: Optional[str] = None,
              room: Optional[str] = None, weekday: Optional[int] = None, on: Optional[str] = None,
              q: Optional[str] = None, admin=Admin):
    if on:
        try:
            ctx = college.day_context(date.fromisoformat(on))
        except ValueError:
            raise HTTPException(422, "Use a YYYY-MM-DD date")
    else:
        ctx = None
    rows = college.filter_timetable(department, semester, section, room, weekday, on, q)
    message = None
    if ctx and not ctx["covered"]:
        message = "No verified calendar is available for this date. Clear the date to view the recurring timetable."
    elif ctx and not ctx["instructional"]:
        message = "No classes are expected on this date: " + (ctx["holiday"] or "outside the term or a Sunday") + "."
    all_rows = college.timetable()
    return {"rows": rows, "count": len(rows), "date_context": ctx, "message": message,
            "facets": {"departments": sorted({r["department"] for r in all_rows}),
                       "semesters": sorted({r["semester"] for r in all_rows}),
                       "sections": sorted({r["section"] for r in all_rows}, key=lambda s: (len(s), s)),
                       "rooms": sorted({x for r in all_rows for x in r["rooms"]})},
            "sources": college.sources()}


@app.get("/api/college/calendar")
def calendar(year: int, month: Optional[int] = None, admin=Admin):
    if month:
        return {**college.month_view(year, month), "meta": college.calendar()["meta"]}
    return {"year": year, "months": [college.month_view(year, m) for m in range(1, 13)], "meta": college.calendar()["meta"],
            "events": [e for e in college.calendar()["events"] if e["start"][:4] == str(year)]}


@app.get("/api/college/sources")
def college_sources(admin=Admin):
    return college.sources()


# ---------------------------------------------------------------- simulation controls (admin only)

def step(db, run, start):
    end = start+STEP
    sample(db,run,start)
    actions.measure(db,run,start,end)
    actions.expire(db,run,end)
    actions.execute_due(db,run,end)
    scan(db,run,end)
    forecasting.save(db,run,end)
    return end


@app.post("/api/simulation/advance")
def advance(cmd: ClockCommand, admin=Admin):
    with transaction(True) as db:
        run,start = check_clock(db,cmd,admin)
        return {"run":run,"clock":step(db,run,start).isoformat()}


class JumpCommand(ClockCommand):
    until: str = Field(pattern=r"^([01]\d|2[0-3]):[0-5]\d$")


@app.post("/api/simulation/jump")
def jump(cmd: JumpCommand, admin=Admin):
    """Advance 15 minutes at a time to a later clock time today (or tomorrow if it has passed), at most 24 hours."""
    hour, minute = map(int, cmd.until.split(":"))
    with transaction(True) as db:
        run,now = check_clock(db,cmd,admin)
        target = now.replace(hour=hour, minute=minute - minute % 15, second=0, microsecond=0)
        if target <= now: target += timedelta(days=1)
        while now < target:
            now = step(db,run,now)
        pending = db.execute("SELECT COUNT(*) FROM recommendations WHERE run=? AND status='pending'",(run,)).fetchone()[0]
        return {"run":run,"clock":now.isoformat(),
                "reason":f"Jumped to {now.strftime('%H:%M')} IST. {pending} recommendation{'s' if pending != 1 else ''} awaiting approval."}


@app.post("/api/simulation/occupancy")
def occupancy(cmd: OccupancyCommand, admin=Admin):
    with transaction(True) as db:
        run,now = check_clock(db,cmd,admin)
        if cmd.room not in ROOMS or cmd.occupants > ROOMS[cmd.room]["capacity"]:
            raise HTTPException(422,"Invalid room or occupant count")
        db.execute("""INSERT INTO overrides VALUES (?,?,?)
                   ON CONFLICT(run,room) DO UPDATE SET occupants=excluded.occupants""",(run,cmd.room,cmd.occupants))
        if cmd.occupants:
            for rec in db.execute("SELECT * FROM recommendations WHERE run=? AND room=? AND status IN ('pending','deferred')",
                                  (run,cmd.room)).fetchall():
                actions.record(db,rec,now,"invalidate","blocked",
                               "An occupant returned before execution (simulated occupancy event). Shutdown cancelled.","system")
        return room_data(db,run,cmd.room,now)


@app.post("/api/simulation/reset")
def restart(cmd: ClockCommand, admin=Admin):
    with transaction(True) as db:
        check_clock(db,cmd,admin)
        return demo_sessions.begin(db, admin['token'], auth.now())


# ---------------------------------------------------------------- ingestion (devices and admins)

@app.post("/api/ingest/readings")
async def ingest_readings(request: Request):
    device = ingestion.device_for_key(request.headers.get("X-Device-Key"))
    if device:
        source, allowed = "device:" + device["device_id"], set(device["rooms"])
    elif request.headers.get("X-Device-Key"):
        raise HTTPException(401, "Unknown or inactive device key.")
    else:
        admin = auth.require_admin(request)
        source, allowed = "admin:" + admin["campus_id"], None
    body = await request.body()
    if len(body) > 2_000_000:
        raise HTTPException(413, "Batch larger than 2 MB")
    try:
        rows = ingestion.parse(body, request.headers.get("content-type", ""))
    except (ValueError, KeyError, TypeError) as e:
        raise HTTPException(422, "Body must be CSV with a header row or JSON {\"readings\": [...]}") from e
    if not isinstance(rows, list):
        raise HTTPException(422, "Expected a list of readings")
    with transaction(True) as db:
        try:
            return {"source": source, **ingestion.ingest(db, rows, source, allowed)}
        except ValueError as e:
            raise HTTPException(413, str(e)) from e


class RealReading(BaseModel):
    interval_end: datetime
    kw: float


class RealBatch(BaseModel):
    readings: list[RealReading] = Field(max_length=5000)


@app.post("/api/ingest/real-meter")
def ingest_real_meter(batch: RealBatch, admin=Admin):
    """Stream readings for the real meter (admin session + CSRF). Same checks as the replay: 15-minute boundary,
    not in the future, plausible range, idempotent by interval. Conflicting values are refused, never overwritten."""
    now = datetime.now(ingestion.IST)
    out = {"accepted": 0, "duplicates": 0, "rejected": 0, "reasons": {}}
    with transaction(True) as db:
        for r in batch.readings:
            t = r.interval_end.astimezone(ingestion.IST) if r.interval_end.tzinfo else None
            reason = "interval_end must include a timezone offset" if t is None else real_meter.validate(t, r.kw, now)
            if not reason:
                old = db.execute("SELECT kw FROM real_readings WHERE meter=? AND interval_end=?", (real_meter.METER, t.isoformat())).fetchone()
                if old and old[0] == r.kw:
                    out["duplicates"] += 1
                    continue
                if old:
                    reason = "Conflicts with an existing reading for this interval"
                else:
                    db.execute("INSERT INTO real_readings VALUES (?,?,?,?,?)", (real_meter.METER, t.isoformat(), r.kw, "admin:" + admin["campus_id"], now.isoformat()))
                    out["accepted"] += 1
                    continue
            out["rejected"] += 1
            out["reasons"][reason] = out["reasons"].get(reason, 0) + 1
    return out


@app.get("/api/data-quality")
def data_quality(admin=Admin):
    with transaction() as db:
        run = demo_sessions.current(db, admin)
        sim = db.execute("""SELECT COUNT(*), SUM(CASE WHEN kw IS NULL THEN 1 ELSE 0 END), SUM(CASE WHEN quality != 'complete' THEN 1 ELSE 0 END) FROM simulation_readings WHERE run=?""",
                         (run["id"],)).fetchone()
        per_room = {r[0]: r for r in db.execute(
            """SELECT room, COUNT(*), MIN(time), MAX(time), SUM(CASE WHEN kw IS NULL THEN 1 ELSE 0 END), SUM(CASE WHEN quality != 'complete' THEN 1 ELSE 0 END),
                      SUM(CASE WHEN occupants IS NULL THEN 1 ELSE 0 END) FROM simulation_readings WHERE run=? GROUP BY room""", (run["id"],))}
        rooms = []
        for key, room in ROOMS.items():
            r = per_room.get(key)
            first, last = (datetime.fromisoformat(r[2]), datetime.fromisoformat(r[3])) if r else (None, None)
            expected = int((last - first).total_seconds() // 900) + 1 if r else 0
            rooms.append({"room": key, "name": room["name"], "rows": r[1] if r else 0,
                          "first": r[2] if r else None, "last": r[3] if r else None,
                          "missing_intervals": max(0, expected - r[1]) if r else 0,
                          "missing_kw": r[4] if r else 0, "not_complete": r[5] if r else 0,
                          "missing_occupancy": r[6] if r else 0})
        return {"ingested": ingestion.quality(db),
                "simulation": {"readings": sim[0], "missing_kw": sim[1] or 0, "not_complete": sim[2] or 0,
                               "label": "Simulated readings for the current run", "rooms": rooms},
                "devices": [{"device_id": d["device_id"], "rooms": d["rooms"]} for d in ingestion.devices().values()]}


def sample_batch(now):
    """A small device batch for the demo: four good Lab A readings and three rows the checks reject."""
    end = now.replace(minute=now.minute // 15 * 15, second=0, microsecond=0)
    good = [{"room": "lab-a", "interval_end": (end - STEP * i).isoformat(), "kw": kw, "occupants": 0,
             "temperature_c": 27.4} for i, kw in zip(range(4, 0, -1), (2.41, 2.39, 0.42, 0.40))]
    bad = [{"room": "lab-a", "interval_end": (end - STEP * 5 + timedelta(minutes=7)).isoformat(), "kw": 2.4, "occupants": 0},
           {"room": "lab-a", "interval_end": (end - STEP * 6).isoformat(), "kw": 2.4, "occupants": 0, "mac": "aa:bb:cc:dd:ee:ff"},
           {"room": "lab-a", "interval_end": (end - STEP * 7).isoformat(), "kw": 999, "occupants": 0}]
    return good + bad


@app.post("/api/data-quality/sample")
def load_sample(admin=Admin):
    now = datetime.now(ingestion.IST)
    with transaction(True) as db:
        return {"source": "admin:sample", **ingestion.ingest(db, sample_batch(now), "admin:sample", None, now)}


@app.api_route("/api/{path:path}", methods=["GET", "POST", "PUT", "DELETE", "PATCH"])
def unknown_api(path: str):
    raise HTTPException(404, "Not found")


dist = ROOT / "frontend/dist"
if dist.is_dir():
    app.mount("/assets", StaticFiles(directory=dist / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        return FileResponse(dist / "index.html", headers={"Cache-Control": "no-store"})
