"""Simulated meters, occupancy and equipment for the demo floor.

Schedules come from two places. The three demo rooms keep their scenario sessions. Rooms with a
`timetable_room` take their sessions from the verified BMSIT&M timetable. Both are gated by the
verified academic calendar: holidays and dates outside the term have no scheduled use.
Occupancy counts, weather, equipment telemetry and meter readings are simulated.
"""
import json
import math
import random
import zlib
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from uuid import uuid4

from . import college
from .storage import ROOT

ROOMS = {r["id"]: r for r in json.loads((ROOT / "scenarios/floor.json").read_text(encoding="utf-8-sig"))}
STEP = timedelta(minutes=15)
IST = timezone(timedelta(hours=5, minutes=30))
START = datetime(2026, 12, 10, 12, tzinfo=IST)
MIDNIGHT = START.replace(hour=0)
HISTORY_START = MIDNIGHT - timedelta(weeks=7)


def minutes(t):
    return t.hour * 60 + t.minute


@lru_cache(maxsize=8192)
def sessions(key, day):
    """Scheduled (start, end) minute ranges for one room on one date."""
    room = ROOMS[key]
    ctx = college.day_context(day)
    if room.get("timetable_room"):
        spans = sorted((r["start_min"], r["end_min"]) for r in college.classes_in_room(room["timetable_room"], day))
        merged = []
        for start, end in spans:
            if merged and start <= merged[-1][1]:
                merged[-1] = (merged[-1][0], max(end, merged[-1][1]))
            else:
                merged.append((start, end))
        return tuple(merged)
    if room["session"] and day.weekday() < 5 and ctx["instructional"]:
        return (tuple(room["session"]),)
    return ()


def scheduled(room, t):
    m = minutes(t)
    return any(s <= m < e for s, e in sessions(room["id"], t.date()))


def instructional(t):
    return college.day_context(t.date())["instructional"]


def assessment(t):
    return college.day_context(t.date())["assessment"] is not None


@lru_cache(maxsize=8192)
def equipment_window(key, day):
    """Minutes during which non-essential equipment runs under the original (unoptimised) schedule."""
    room = ROOMS[key]
    if room.get("timetable_room"):
        spans = sessions(key, day)
        if not spans:
            return None
        # Simulated: staff switch lights on before the first class and often leave them on afterwards.
        # The lag is random per room and day (seeded), so it is not recoverable from model features.
        lag = rng(key, day.isoformat()).choice([0, 0, 15, 15, 30, 45, 60, 90])
        if key == "cvr-411c" and day == START.date():
            lag = 90  # Demo day: the lab's workstations are left on after the last lab, a second actionable case.
        return spans[0][0] - 15, spans[-1][1] + lag
    if day.weekday() < 5 and college.day_context(day)["instructional"]:
        return 540, room["base_end"]
    return None


def rng(*parts):
    """Seeded random generator for one key, so every run reproduces the same synthetic data."""
    return random.Random(zlib.crc32("|".join(map(str, parts)).encode()))


def forecast_temperature(t):
    return round(26 + 4 * math.sin((minutes(t) - 540) * math.tau / 1440)
                 + 1.5 * math.cos(t.toordinal() / 4), 1)


def temperature(t):
    # Observed weather includes a disturbance unavailable at forecast issue time.
    return round(forecast_temperature(t) + 0.8 * math.sin(t.toordinal() * 1.7 + minutes(t) / 90), 1)


def occupancy(room, t):
    if scheduled(room, t):
        if room.get("timetable_room"):
            # Simulated attendance between 80% and 100% of the simulated headcount.
            return round(room["headcount"] * (0.8 + 0.2 * abs(math.sin(t.toordinal() + minutes(t) / 55))))
        return 18 if room["id"] == "lab-a" else 22
    if room["id"] == "class-b" and t.weekday() < 5 and instructional(t) and 960 <= minutes(t) < 1080:
        return 6
    # Simulated history: now and then a student comes back to Lab A in the evening (never on the demo day).
    if (room["id"] == "lab-a" and t.date() < START.date() and t.weekday() < 5 and instructional(t)
            and t.toordinal() % 11 == 0 and 1020 <= minutes(t) < 1050):
        return 2
    return 0


def at_minute(t, minute):
    return t.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(minutes=minute)


def devices(room, t, occupants, switched=()):
    window = equipment_window(room["id"], t.date())
    result = []
    for item in room["equipment"]:
        on = item["essential"] or occupants > 0 or bool(window and window[0] <= minutes(t) < window[1])
        if item["id"] in switched and not item["essential"] and occupants == 0:
            on = False
        result.append({**item, "state": "on" if on else "off", "current_kw": item["kw"] if on else 0})
    return result


def historical_kw(room, end):
    t = end - STEP
    load = sum(d["current_kw"] for d in devices(room, t, occupancy(room, t)))
    # Deterministic variation in class utilization, cooling and occasional evening sessions.
    day = t.toordinal()
    if room["id"] == "lab-a" and day % 4 and not scheduled(room, t) and minutes(t) >= 960:
        load = room["idle_kw"]
    if room["id"] == "server-c":
        load += 0.08 * (temperature(t) - 25)
    if scheduled(room, t):
        load += 0.3 * math.sin(day + minutes(t) / 160)
    # Unmodelled variation: meter noise plus behaviour the features cannot see (seeded, reproducible).
    r = rng(room["id"], t.isoformat())
    load += r.gauss(0, 0.03 + 0.05 * load)
    if r.random() < 0.02 and not scheduled(room, t):
        load += sum(d["kw"] for d in room["equipment"] if not d["essential"]) * 0.5
    return round(max(load, 0), 3)


def new_run(db):
    run = uuid4().hex
    db.execute("INSERT INTO runs VALUES (?,?)", (run, START.isoformat()))
    t = HISTORY_START + STEP
    rows = []
    while t <= START:
        for key, room in ROOMS.items():
            n = occupancy(room, t - STEP)
            kw = historical_kw(room, t) if t <= MIDNIGHT else sum(
                d["current_kw"] for d in devices(room, t - STEP, n))
            rows.append((run, key, t.isoformat(), kw, n, temperature(t - STEP), "complete"))
        t += STEP
    db.executemany("INSERT INTO readings VALUES (?,?,?,?,?,?,?)", rows)
    return run


def state(db, run, key, t, reference=False):
    room = ROOMS[key]
    override = db.execute("SELECT occupants FROM overrides WHERE run=? AND room=?", (run,key)).fetchone()
    n = override[0] if override else occupancy(room, t)
    switched = [] if reference else [r[0] for r in db.execute(
        "SELECT equipment FROM switches WHERE run=? AND room=? AND until_time>?", (run,key,t.isoformat()))]
    return n, devices(room, t, n, switched)


def switch_off(db, rec):
    db.execute("""INSERT INTO switches VALUES (?,?,?,?)
                   ON CONFLICT(run,room,equipment) DO UPDATE SET until_time=excluded.until_time""",
               (rec["run"],rec["room"],rec["equipment"],rec["horizon"]))


def sample(db, run, start):
    end = (start + STEP).isoformat()
    for key in ROOMS:
        n, equipment = state(db, run, key, start)
        kw = sum(d["current_kw"] for d in equipment)
        db.execute("INSERT INTO readings VALUES (?,?,?,?,?,?,?)",
                   (run,key,end,kw,n,temperature(start),"complete"))
    db.execute("UPDATE runs SET clock=? WHERE id=?", (end,run))
