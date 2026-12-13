"""Self-service analyst accounts with one private campus dataset per owner."""
import csv
import hashlib
import io
import time as systime
import json
import math
import uuid
import httpx
import re
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


def campus_zone(name):
    if name == "Asia/Kolkata":
        return timezone(timedelta(hours=5, minutes=30))
    if name == "UTC":
        return timezone.utc
    return ZoneInfo(name)

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from pydantic import AwareDatetime, BaseModel, Field

from . import account_model, auth, demand, live, rates
from .storage import transaction

router = APIRouter()
# Keys are also the CSV headers. A trailing ? marks optional columns.
DATASETS = {
    "rooms": "room,name,type,capacity,idle_kw?",
    "equipment": "room,equipment,category,rated_kw,current_kw,state,essential,shutdown_permitted",
    "timetable": "room,weekday,start,end,department?,semester?,section?,subject?,effective_from?",
    "calendar": "date,event,type",
    "readings": "room,interval_end,kw,occupants?,temperature_c?",
    "weather": "forecast_time,temperature_c",
}
LABELS = {"rooms":"Rooms", "equipment":"Equipment inventory", "timetable":"Class timetable",
          "calendar":"Academic calendar", "readings":"Meter and occupancy readings", "weather":"Weather forecast"}
# Where a room's people count comes from when no fresh measured count exists.
OCCUPANCY_MODES = ("timetable", "sensor", "csv")
# Idle load assumed for a room with no idle_kw and no essential equipment listed.
DEFAULT_IDLE_KW = 0.3
CLOSED_DAY_TYPES = {"holiday", "vacation", "break", "closed"}
FRESH = timedelta(minutes=30)


class OutdoorWeather(BaseModel):
    temperature_c: float = Field(ge=-100, le=75, allow_inf_nan=False)
    as_of: datetime
    source: str = Field(pattern="^(Manual|Open-Meteo)$")
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    weather_code: int | None = None


@router.get("/api/account/weather", response_model=OutdoorWeather)
def current_weather(latitude: float = Query(ge=-90, le=90), longitude: float = Query(ge=-180, le=180)):
    try:
        response = live.fetch_weather({"latitude":latitude, "longitude":longitude,
                                     "current":"temperature_2m,weather_code","timeformat":"unixtime"})
        response.raise_for_status()
        current = response.json()["current"]
        return OutdoorWeather(temperature_c=current["temperature_2m"], weather_code=current["weather_code"],
                              as_of=datetime.fromtimestamp(current["time"],timezone.utc), source="Open-Meteo",
                              latitude=latitude,longitude=longitude)
    except (httpx.HTTPError, KeyError, TypeError, ValueError, OverflowError, OSError):
        raise HTTPException(503,"Weather service unavailable. Retry or enter the outdoor temperature manually.")


class Setup(BaseModel):
    campus: str = Field(min_length=1, max_length=120)
    timezone: str = Field(default="Asia/Kolkata", max_length=80)
    tariff: float = Field(ge=0, le=10000, allow_inf_nan=False)
    emissions: float = Field(ge=0, le=100, allow_inf_nan=False)
    datasets: dict[str, str]
    outdoor_weather: OutdoorWeather | None = None
    occupancy_mode: str = Field(default="timetable", pattern="^(timetable|sensor|csv)$")


class Signup(Setup):
    name: str = Field(min_length=1, max_length=100)
    email: str = Field(max_length=64)
    password: str = Field(min_length=10,max_length=256)


def validate_setup(body):
    def invalid(message):
        raise HTTPException(422, message)
    if not body.campus.strip():
        invalid("Enter your campus name.")
    try:
        campus_zone(body.timezone)
    except (ZoneInfoNotFoundError, ValueError):
        invalid("Use a timezone such as Asia/Kolkata.")
    if set(body.datasets) - DATASETS.keys() or sum(map(len,body.datasets.values())) > 2_000_000:
        invalid("Use the supported CSV sections and at most 2 MB of data.")
    rooms, seen = {}, set()
    for kind, spec in DATASETS.items():
        raw = body.datasets.get(kind, "").strip().lstrip("\ufeff")
        if not raw:
            continue
        reader = csv.DictReader(io.StringIO(raw))
        fields = [f.rstrip("?") for f in spec.split(",")]
        required = {f for f in spec.split(",") if not f.endswith("?")}
        heads = reader.fieldnames or []
        if not required.issubset(heads) or set(heads)-set(fields) or len(heads)!=len(set(heads)):
            invalid(f"{LABELS[kind]}: use the column headings shown in the form.")
        try:
            for row in reader:
                if None in row or any(not (row.get(f) or "").strip() for f in required):
                    raise ValueError("missing or extra values")
                room = row.get("room")
                if room and kind != "rooms" and room not in rooms:
                    raise ValueError(f"unknown room {room}")
                for key in ("idle_kw","rated_kw","current_kw","kw","temperature_c","capacity","occupants"):
                    if row.get(key):
                        val = int(row[key]) if key in ("capacity","occupants") else float(row[key])
                        if not math.isfinite(val) or (key != "temperature_c" and val < 0):
                            raise ValueError(f"invalid {key}")
                if room and row.get("occupants") and int(row["occupants"]) > rooms[room]:
                    raise ValueError("occupants exceed room capacity")
                if kind == "rooms":
                    if room in rooms: raise ValueError("duplicate room ID")
                    if int(row["capacity"]) < 1: raise ValueError("capacity must be at least 1")
                    if len(room) > 80: raise ValueError("room ID must be at most 80 characters")
                    rooms[room] = int(row["capacity"])
                if kind == "equipment":
                    if any(row[k].lower() not in ("true","false") for k in ("essential","shutdown_permitted")):
                        raise ValueError("use true or false for equipment permissions")
                    if row["essential"].lower()==row["shutdown_permitted"].lower()=="true":
                        raise ValueError("essential equipment must be protected")
                if kind == "timetable":
                    if row["weekday"].title() not in "Monday Tuesday Wednesday Thursday Friday Saturday Sunday".split():
                        raise ValueError("use a full weekday name")
                    start, end = time.fromisoformat(row["start"]), time.fromisoformat(row["end"])
                    if start.tzinfo or end.tzinfo: raise ValueError("use campus local times without offsets")
                    if end <= start:
                        raise ValueError("end must follow start")
                for field in ("date","effective_from"):
                    if row.get(field): date.fromisoformat(row[field])
                if kind in ("readings","weather"):
                    stamp = datetime.fromisoformat(row["interval_end" if kind=="readings" else "forecast_time"])
                    if stamp.utcoffset() is None: raise ValueError("include the time zone offset")
                    if kind == "readings":
                        stamp = stamp.astimezone(timezone.utc)
                        if stamp.minute % 15 or stamp.second or stamp.microsecond:
                            raise ValueError("use a 15-minute interval end")
                        if stamp > live.now(): raise ValueError("reading time is in the future")
                        if (room,stamp) in seen: raise ValueError("duplicate room and interval")
                        seen.add((room,stamp))
        except (ValueError, csv.Error, OverflowError) as exc:
            invalid(f"{LABELS[kind]}, row {reader.line_num}: {exc}")
    if not rooms: invalid("Enter at least one room to create your campus.")
    return json.dumps(body.model_dump(mode="json",include=set(Setup.model_fields)),ensure_ascii=False)


def idle_kw(room, equipment):
    """The room's stated idle load, else its essential equipment, else a small default."""
    if (room.get("idle_kw") or "").strip():
        return float(room["idle_kw"])
    essential = [float(e["current_kw"]) for e in equipment
                 if e["room"] == room["room"] and e["essential"].lower() == "true"]
    return round(sum(essential), 3) if essential else DEFAULT_IDLE_KW


def closed_day(tables, day):
    for row in tables.get("calendar", []):
        if row["date"] == day.isoformat() and row["type"].strip().lower() in CLOSED_DAY_TYPES:
            return row["event"]


def in_class(tables, room, local):
    """True when the room's weekly timetable has a class at this local time."""
    return any(s["room"] == room and (s.get("effective_from") or "") <= local.date().isoformat()
               and s["weekday"].title() == local.strftime("%A")
               and time.fromisoformat(s["start"]) <= local.time() < time.fromisoformat(s["end"])
               for s in tables.get("timetable", []))


def estimate(tables, room, local):
    """Expected people from the timetable: full capacity during a class, none otherwise or on a closed day."""
    closed = closed_day(tables, local.date())
    if closed:
        return 0, f"Closed day: {closed}"
    if in_class(tables, room["room"], local):
        return int(room["capacity"]), "Class scheduled"
    return 0, "No class scheduled"


@router.get("/api/account/fields")
def fields():
    return [{"key":k,"label":LABELS[k],"columns":v} for k,v in DATASETS.items()]


@router.post("/api/auth/register")
def register(body: Signup, request: Request, response: Response):
    identity = body.email.strip().upper()
    if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", identity) or not body.name.strip():
        raise HTTPException(422, "Enter a full name and valid email.")
    setup = validate_setup(body)
    hashed = auth.hash_password(body.password)
    with transaction(True) as db:
        if auth.find_account(db, identity):
            raise HTTPException(409, "That account already exists. Sign in instead.")
        db.execute("INSERT INTO analyst_accounts(campus_id,name,password_hash,campus,setup) VALUES(?,?,?,?,?)",
                   (identity,body.name.strip(),hashed,body.campus.strip(),setup))
        code = new_recovery_code(db, identity)
    result = auth.issue_session({"campus_id":identity,"name":body.name.strip(),"role":auth.ANALYST_ROLE}, response, request)
    result["recovery_code"] = code
    # The password was just typed, so the new account can make keys and changes for the next few minutes.
    token = response.headers.get("set-cookie","").split(auth.COOKIE + "=",1)[1].split(";",1)[0]
    with transaction(True) as db: grant(db, hashlib.sha256(token.encode()).hexdigest())
    return result


def analyst(request: Request):
    session = auth.require_account(request)
    if session["role"] != auth.ANALYST_ROLE:
        raise HTTPException(403,"An analysis account is required.")
    return session["campus_id"]


# Forgotten passwords: there is no mail server, so each account gets a one-time recovery code at signup.
RECOVERY_TABLE = "CREATE TABLE IF NOT EXISTS account_recovery (campus_id TEXT PRIMARY KEY, code_hash TEXT NOT NULL)"
RECOVERY_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def new_recovery_code(db, owner):
    import secrets
    raw = "".join(secrets.choice(RECOVERY_ALPHABET) for _ in range(16))
    code = "-".join(raw[i:i+4] for i in range(0, 16, 4))
    db.execute(RECOVERY_TABLE)
    db.execute("""INSERT INTO account_recovery VALUES (?,?)
                   ON CONFLICT(campus_id) DO UPDATE SET code_hash=excluded.code_hash""", (owner, auth.hash_password(code)))
    return code


def normal_code(code):
    raw = re.sub(r"[^A-Z0-9]", "", code.upper())
    return "-".join(raw[i:i+4] for i in range(0, len(raw), 4))


class Reset(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    recovery_code: str = Field(min_length=4, max_length=64)
    password: str = Field(min_length=10, max_length=256)


@router.post("/api/auth/reset")
def reset_password(body: Reset, request: Request):
    """Set a new password with the account's recovery code. The code is used up and a new one is returned."""
    owner = body.email.strip().upper()
    client = request.client.host if request.client else "local"
    with transaction(True) as db:
        db.execute(RECOVERY_TABLE)
        if auth._throttled(db, owner, client):
            raise HTTPException(429, "Too many failed attempts. Wait 15 minutes and try again.")
        row = db.execute("SELECT code_hash FROM account_recovery WHERE campus_id=?", (owner,)).fetchone()
    stored = row[0] if row else auth.hash_password("unused", "00" * 16)
    if not auth.verify_password(normal_code(body.recovery_code), stored) or not row:
        with transaction(True) as db:
            db.execute("INSERT INTO login_attempts VALUES (?,?,?)", (owner, client, systime.time()))
        raise HTTPException(403, "That email and recovery code do not match.")
    with transaction(True) as db:
        db.execute("UPDATE analyst_accounts SET password_hash=? WHERE campus_id=?", (auth.hash_password(body.password), owner))
        db.execute("DELETE FROM sessions WHERE campus_id=?", (owner,))
        db.execute("DELETE FROM login_attempts WHERE campus_id=?", (owner,))
        code = new_recovery_code(db, owner)
    return {"reset": True, "recovery_code": code}


# Every change or deletion of campus data needs the password, typed in the last 10 minutes of this session.
CONFIRM_WINDOW = timedelta(minutes=10)
CONFIRM_TABLE = "CREATE TABLE IF NOT EXISTS session_confirmed (token TEXT PRIMARY KEY, until TEXT NOT NULL)"


def grant(db, token):
    db.execute(CONFIRM_TABLE)
    until = auth.now() + CONFIRM_WINDOW
    db.execute("""INSERT INTO session_confirmed VALUES (?,?)
                   ON CONFLICT(token) DO UPDATE SET until=excluded.until""", (token, until.isoformat()))
    return until


def confirmed_until(db, token):
    db.execute(CONFIRM_TABLE)
    row = db.execute("SELECT until FROM session_confirmed WHERE token=?", (token,)).fetchone()
    until = datetime.fromisoformat(row[0]) if row else None
    return until if until and until > auth.now() else None


def confirmed(request: Request):
    """Like analyst(), but refuses with 428 unless the password was confirmed recently."""
    session = auth.require_account(request)
    if session["role"] != auth.ANALYST_ROLE:
        raise HTTPException(403,"An analysis account is required.")
    with transaction(True) as db:
        if not confirmed_until(db, session["token"]):
            raise HTTPException(428, "Confirm your password to change campus data.")
    return session["campus_id"]


class Password(BaseModel):
    password: str = Field(min_length=1, max_length=256)


@router.get("/api/account/confirm")
def confirm_status(request: Request, owner=Depends(analyst)):
    session = auth.require_account(request)
    with transaction(True) as db:
        until = confirmed_until(db, session["token"])
    return {"confirmed": bool(until), "until": until.isoformat() if until else None}


@router.post("/api/account/confirm")
def confirm(body: Password, request: Request, owner=Depends(analyst)):
    session = auth.require_account(request)
    client = request.client.host if request.client else "local"
    with transaction(True) as db:
        if auth._throttled(db, owner, client):
            raise HTTPException(429, "Too many wrong passwords. Wait 15 minutes and try again.")
        stored = db.execute("SELECT password_hash FROM analyst_accounts WHERE campus_id=?", (owner,)).fetchone()[0]
    if not auth.verify_password(body.password, stored):
        with transaction(True) as db:
            db.execute("INSERT INTO login_attempts VALUES (?,?,?)", (owner, client, systime.time()))
        raise HTTPException(403, "That password is not correct.")
    with transaction(True) as db:
        until = grant(db, session["token"])
    return {"confirmed": True, "until": until.isoformat()}


@router.post("/api/account/devices/key")
def device_key(room: str, owner=Depends(confirmed)):
    return live.connect(owner,room)


@router.post("/api/account/devices/revoke")
def revoke_key(room: str, owner=Depends(confirmed)):
    with transaction(True) as db:
        live.initialize(db)
        removed = db.execute("DELETE FROM campus_devices WHERE owner=? AND room=?", (owner, room)).rowcount
    if not removed: raise HTTPException(404, "That room has no key.")
    return {"revoked": True, "room": room}


class DeleteReadings(BaseModel):
    source: str = Field(pattern="^(device|manual)$")
    room: str | None = Field(default=None, max_length=80)


@router.post("/api/account/readings/delete")
def delete_readings(body: DeleteReadings, owner=Depends(confirmed)):
    table = {"device": "campus_samples", "manual": "campus_manual"}[body.source]
    with transaction(True) as db:
        live.initialize(db)
        if body.room:
            removed = db.execute(f"DELETE FROM {table} WHERE owner=? AND room=?", (owner, body.room)).rowcount
        else:
            removed = db.execute(f"DELETE FROM {table} WHERE owner=?", (owner,)).rowcount
    return {"deleted": removed}


class DeleteAccount(BaseModel):
    email: str = Field(min_length=3, max_length=320)


@router.post("/api/account/delete")
def delete_account(body: DeleteAccount, response: Response, owner=Depends(confirmed)):
    if body.email.strip().upper() != owner:
        raise HTTPException(422, "Type your account email exactly to delete the account.")
    with transaction(True) as db:
        live.initialize(db)
        db.execute(ACTION_TABLE)
        for table in ("campus_devices", "campus_samples", "campus_manual", "campus_actions", "campus_rates"):
            db.execute(f"DELETE FROM {table} WHERE owner=?", (owner,))
        db.execute(RECOVERY_TABLE)
        db.execute(CONFIRM_TABLE)
        db.execute("DELETE FROM account_recovery WHERE campus_id=?", (owner,))
        db.execute("DELETE FROM login_attempts WHERE campus_id=?", (owner,))
        db.execute("DELETE FROM session_confirmed WHERE token IN (SELECT token FROM sessions WHERE campus_id=?)",
                   (owner,))
        db.execute("DELETE FROM sessions WHERE campus_id=?", (owner,))
        db.execute("DELETE FROM analyst_accounts WHERE campus_id=?", (owner,))
    account_model.forget(owner)
    response.delete_cookie(auth.COOKIE, path="/")
    return {"deleted": True}


@router.post("/api/account/recovery")
def replace_recovery(owner=Depends(confirmed)):
    """Make a new recovery code (the old one stops working). Needs the password."""
    with transaction(True) as db:
        return {"recovery_code": new_recovery_code(db, owner)}


@router.post("/api/campus/readings")
def sensor_reading(body: live.Sample, request: Request):
    return live.receive(request.headers.get("X-Device-Key",""),body)


class RoomCount(BaseModel):
    room: str = Field(min_length=1, max_length=80)
    occupants: int = Field(ge=0, le=100000, strict=True)
    kw: float | None = Field(default=None, ge=0, le=100000, allow_inf_nan=False)


@router.post("/api/account/rooms/count")
def set_count(body: RoomCount, owner=Depends(analyst)):
    # A live count is like a sensor reading, so it needs a signed-in session but not the password every 10 minutes.
    # Deleting typed counts still needs the password (Campus data, Readings you added).
    return live.manual(owner, body.room, body.occupants, body.kw)


def _campus_data(db, owner, *, include_sources=False):
    row = db.execute("SELECT setup,revision FROM analyst_accounts WHERE campus_id=?", (owner,)).fetchone()
    if not row:
        raise HTTPException(404, "Campus account no longer exists.")
    setup = json.loads(row["setup"])
    tables = {k: list(csv.DictReader(io.StringIO(v.strip().lstrip("\ufeff")))) for k, v in setup["datasets"].items()}
    tables["readings"], signals, devices = live.merged_readings(db, owner, setup, tables.get("readings", []),
                                                               include_sources=include_sources)
    # The merge orders all sources newest first, including count-only events.
    latest = {}
    for reading in tables["readings"]:
        if reading.get("kw") not in (None, ""):
            latest.setdefault(reading["room"], reading)
    return setup, row["revision"], tables, signals, devices, latest


def _current_flags(tables, latest, signals, zone, mode, revision, now):
    flags = []
    rooms = {r["room"]: r for r in tables["rooms"]}
    equipment = tables.get("equipment", [])
    recent_counts = {s["room"]:s for s in signals if s["signal"]=="Occupancy (people)"}
    local = now.astimezone(zone)
    for room, r in latest.items():
        end = datetime.fromisoformat(r["interval_end"])
        start = (end - timedelta(minutes=15)).astimezone(zone)
        excess = float(r["kw"]) - idle_kw(rooms[room], equipment)
        has_schedule = any(s["room"] == room for s in tables.get("timetable",[]))
        expected_use = in_class(tables, room, start) and not closed_day(tables, start.date())
        if not now - FRESH <= end <= now: continue
        if in_class(tables, room, local) and not closed_day(tables, local.date()): continue
        count = recent_counts.get(room,{})
        # Counters report on change, independently of the quarter-hour meter.
        measured = count.get("last_reading") and now - FRESH <= datetime.fromisoformat(count["last_reading"]) <= now
        if measured:
            empty, source = int(count["value"]) == 0, count["source"]
        elif mode == "timetable":
            empty, source = estimate(tables, rooms[room], local)[0] == 0, "Timetable estimate"
        else:
            empty = False
        # A measured empty room counts even without a schedule; an estimate needs the schedule to mean anything.
        if (has_schedule or measured) and not expected_use and empty and round(excess, 9) > 0.15:
            # Bind a click to the power, occupancy and inventory the operator reviewed.
            evidence = [revision, r, count if measured else source, equipment, rooms[room]]
            fingerprint = hashlib.sha256(json.dumps(evidence, sort_keys=True).encode()).hexdigest()
            flags.append({"reading_revision": fingerprint, "switch_off": suggestion(switchable(equipment, room), round(excess, 3)),
                          "room":room,"interval_end":r["interval_end"],"interval_end_utc":end.astimezone(timezone.utc).isoformat(),"kw":float(r["kw"]),"excess_kw":round(excess,3),
                          "potential_kwh":round(excess*0.25,3),"occupancy_source":source})
    return flags


def weekly_projection(readings):
    projection = []
    if readings:
        issued = datetime.fromisoformat(readings[0]["interval_end"]).astimezone(timezone.utc)
        for r in reversed(readings):
            target = datetime.fromisoformat(r["interval_end"]).astimezone(timezone.utc) + timedelta(days=7)
            if issued < target <= issued + timedelta(days=1):
                projection.append({"room": r["room"], "interval_end": target.isoformat(), "baseline_kw": r["kw"]})
    return projection


@router.get("/api/account/pilot")
def pilot_report(room: str, control: str, start: date | None = None, end: date | None = None,
                 owner=Depends(analyst)):
    from .pilot import report
    return report(owner, room, control, start, end)


@router.get("/api/account/workspace")
def workspace(owner=Depends(analyst)):
    with transaction() as db:
        setup, revision, tables, signals, devices, latest = _campus_data(db, owner)
        actions = account_actions(db, owner)
    readings = [r for r in tables["readings"] if r.get("kw") not in (None, "")]
    weather_key = live.location(setup)
    online, failed = live.weather(weather_key) if weather_key else ({}, False)
    if online.get("forecast"):
        tables["weather"] = online["forecast"]
    kwh = math.fsum(float(r["kw"]) * 0.25 for r in readings)
    zone = campus_zone(setup["timezone"])
    mode = setup.get("occupancy_mode", "timetable")
    rooms = {r["room"]: r for r in tables["rooms"]}
    now = live.now()
    local = now.astimezone(zone)
    flags = _current_flags(tables, latest, signals, zone, mode, revision, now)
    projection = weekly_projection(readings)
    # Without a fresh measured count, show the timetable estimate so every room has a number.
    if mode == "timetable":
        for signal in signals:
            if signal["signal"] != "Occupancy (people)" or signal["room"] not in rooms: continue
            if signal["last_reading"] and now - FRESH <= datetime.fromisoformat(signal["last_reading"]) <= now: continue
            if not any(s["room"] == signal["room"] for s in tables.get("timetable", [])): continue
            people, basis = estimate(tables, rooms[signal["room"]], local)
            signal.update(value=str(people), last_reading=local.isoformat(), received=None,
                          source="Timetable estimate", basis=basis)
    extra = insights(tables, setup, signals, readings, latest, projection, flags, zone, mode, devices,
                     model_key=(owner, revision),
                     actions=actions)
    return {"signals":signals,"devices":devices,"current_weather":online.get("current") or setup.get("outdoor_weather"),
            "weather_failed":failed,"setup":{**setup,"occupancy_mode":mode},"revision":revision,"tables":tables,"forecast":projection,"flags":flags,"kwh":kwh,"cost":kwh*setup["tariff"],
            "co2":kwh*setup["emissions"], **extra}


def switchable(equipment, room):
    """Running equipment in the room that may be switched off, largest first."""
    items = [e for e in equipment if e["room"] == room and e["shutdown_permitted"].lower() == "true"
             and e["essential"].lower() != "true" and e.get("state", "on").strip().lower() == "on" and float(e["current_kw"]) > 0]
    return sorted(({"equipment": e["equipment"], "kw": float(e["current_kw"])} for e in items), key=lambda e: -e["kw"])


def suggestion(items, excess):
    picked, total = [], 0.0
    for item in items:
        if total >= excess - 0.05: break
        picked.append(item); total += item["kw"]
    return picked


def waste_intervals(tables, zone, mode, decisions, since, now, *, unassessed=None):
    """One threshold, occupancy rule and set of exclusions for reports and the workspace."""
    rooms = {r["room"]: r for r in tables["rooms"]}
    idle = {key: idle_kw(room, tables.get("equipment", [])) for key, room in rooms.items()}
    scheduled_rooms = {s["room"] for s in tables.get("timetable", [])}
    counts = {}
    schedules = {key: {"timetable": []} for key in rooms}
    for block in tables.get("timetable", []):
        if block["room"] in schedules:
            schedules[block["room"]]["timetable"].append(block)
    for r in reversed(tables["readings"]):  # oldest first, including separate people-counter events
        end = datetime.fromisoformat(r["interval_end"])
        if r.get("occupants") not in (None, ""):
            counts[r["room"]] = (end, int(r["occupants"]))
        if r.get("kw") in (None, ""): continue
        if end < since or end > now or r["room"] not in rooms: continue
        decision = decisions.get((r["room"], end.astimezone(timezone.utc).isoformat()))
        if decision and decision["decision"] == "dismissed": continue
        start = (end - timedelta(minutes=15)).astimezone(zone)
        if in_class(schedules[r["room"]], r["room"], start) and not closed_day(tables, start.date()): continue
        count = counts.get(r["room"])
        measured = bool(count and end - count[0] <= FRESH)
        if measured: empty = count[1] == 0
        elif mode == "timetable" and r["room"] in scheduled_rooms: empty = True
        else:
            if unassessed is not None:
                unassessed[r["room"]] += 1
            continue
        excess = float(r["kw"]) - idle[r["room"]]
        if empty and round(excess, 9) > 0.15:
            yield r["room"], end, excess, measured


def forecast_demand(tables, rooms, readings, projection, flags, tariff, zone, model_key, now, *, weekly_only=False):
    scheduled_rooms = {s["room"] for s in tables.get("timetable", [])}
    # Forecast: a LightGBM model per room (two days of readings or more), else the weekly baseline.
    model = (account_model.forecast(model_key, tables, readings, zone, in_class, closed_day)
             if readings and not weekly_only else None)
    modelled = (model or {}).get("rooms", {})
    issued = max((datetime.fromisoformat(r["interval_end"]).astimezone(timezone.utc) for r in readings), default=None)
    # A what-if scenario only. Never assume a future empty room based on a timetable alone.
    limits = {}
    for flag in flags:
        key = flag["room"]
        if (not issued or not now - account_model.STEP < issued <= now or flag["action"] or not flag["switch_off"]
                or flag["occupancy_source"] == "Timetable estimate" or key not in scheduled_rooms
                or datetime.fromisoformat(flag["interval_end_utc"]) != issued):
            continue
        until = _measurement_end(now, tables, key, zone)
        first_start = issued if now == issued else issued + account_model.STEP
        if first_start + account_model.STEP <= until:
            limits[key] = {"start": first_start, "until": until, "idle_kw": flag["idle_kw"],
                           "switchable_kw": math.fsum(item["kw"] for item in flag["switch_off"])}
    forecast_rooms, forecast_series, peak = demand.summarize(
        rooms, issued, modelled, projection, tariff, zone, limits)
    return issued, forecast_rooms, forecast_series, peak


def insights(tables, setup, signals, readings, latest, projection, flags, zone, mode, devices, model_key=None, actions=()):
    """Friendly per-room views: what each room is doing now, flags with costs, past waste and the forecast."""
    now = live.now()
    local = now.astimezone(zone)
    tariff, factor = setup["tariff"], setup["emissions"]
    rooms = {r["room"]: r for r in tables["rooms"]}
    equipment = tables.get("equipment", [])
    people = {s["room"]: s for s in signals if s["signal"] == "Occupancy (people)"}
    scheduled_rooms = {s["room"] for s in tables.get("timetable", [])}
    closed = closed_day(tables, local.date())
    rooms_now = []
    for key, room in rooms.items():
        r = latest.get(key)
        fresh = bool(r and datetime.fromisoformat(r["interval_end"]) >= now - FRESH)
        idle = idle_kw(room, equipment)
        count = people.get(key, {})
        fresh_count = count.get("last_reading") and now - FRESH <= datetime.fromisoformat(count["last_reading"]) <= now
        occupants = int(count["value"]) if fresh_count else None
        kw = float(r["kw"]) if fresh else None
        if kw is None: status = "No power reading"
        elif any(f["room"] == key for f in flags): status = "Wasting power"
        elif occupants: status = "In use"
        elif occupants is None: status = "No people count"
        elif round(kw - idle, 9) <= 0.15: status = "Empty, idle"
        elif in_class(tables, key, local) and not closed: status = "Class time"
        elif key not in scheduled_rooms: status = "Check: no schedule"
        else: status = "Check recent class"
        rooms_now.append({"room": key, "name": room["name"], "type": room["type"], "capacity": int(room["capacity"]),
                          "idle_kw": round(idle, 3), "kw": kw, "kw_time": r["interval_end"] if r else None,
                          "occupants": occupants, "occupancy_source": count.get("source"), "basis": count.get("basis"),
                          "class_now": in_class(tables, key, local) and not closed, "closed_day": closed,
                          "has_schedule": key in scheduled_rooms, "device": key in devices, "status": status})
    for flag in flags:
        excess = flag["excess_kw"]
        flag.update(name=rooms[flag["room"]]["name"], potential_inr=round(flag["potential_kwh"] * tariff, 2),
                    potential_co2_kg=round(flag["potential_kwh"] * factor, 3), hourly_inr=round(excess * tariff, 2),
                    idle_kw=round(idle_kw(rooms[flag["room"]], equipment), 3))
    action_rows = measure_actions(actions, readings, rooms, tariff, factor)
    decisions = {(a["room"], a["interval_end"]): a for a in reversed(action_rows)}
    by_room = {r["room"]: r for r in rooms_now}
    for flag in flags:
        action = decisions.get((flag["room"], flag["interval_end_utc"]))
        flag["action"] = action
        if action:
            by_room[flag["room"]]["status"] = "Marked not waste" if action["decision"] == "dismissed" else "Switch-off recorded"
    # Past week: intervals outside the schedule (or on closed days) when the room was empty but above idle.
    waste = {key: {"room": key, "name": room["name"], "kwh": 0.0, "intervals": 0, "last": None} for key, room in rooms.items()}
    since = now - timedelta(days=7)
    for key, end, excess, _ in waste_intervals(tables, zone, mode, decisions, since, now):
        w = waste[key]
        w["kwh"] += excess * 0.25
        w["intervals"] += 1
        w["last"] = end.astimezone(timezone.utc).isoformat()
    for w in waste.values():
        w.update(kwh=round(w["kwh"], 3), hours=w["intervals"] / 4, inr=round(w["kwh"] * tariff, 2), co2_kg=round(w["kwh"] * factor, 3))
    issued, forecast_rooms, forecast_series, peak = forecast_demand(
        tables, rooms, readings, projection, flags, tariff, zone, model_key, now)
    total = math.fsum(item["kwh"] for item in forecast_rooms if item["slots"])
    first = min((datetime.fromisoformat(r["interval_end"]) for r in readings), default=None)
    last = max((datetime.fromisoformat(r["interval_end"]) for r in readings), default=None)
    checklist = [
        {"key": "rooms", "done": bool(rooms), "label": "Add your rooms"},
        {"key": "schedule", "done": bool(scheduled_rooms), "label": "Add a class schedule so empty, out-of-hours rooms can be spotted"},
        {"key": "equipment", "done": bool(equipment), "label": "List equipment so WattWise knows what can be switched off"},
        {"key": "power", "done": any(r["kw"] is not None for r in rooms_now),
         "label": "Send a power reading (room key, readings CSV, or a kW value with Set count now)"},
        {"key": "history", "done": any(r["method"] == "LightGBM" for r in forecast_rooms),
         "label": "Collect two complete days of quarter-hour readings to unlock the forecast"},
        {"key": "weather", "done": bool(live.location(setup)), "label": "Set your campus location for live weather (optional)"},
    ]
    return {"rooms_now": rooms_now, "waste_week": sorted(waste.values(), key=lambda w: -w["kwh"]),
            "forecast_rooms": forecast_rooms, "forecast_series": forecast_series, "forecast_peak": peak,
            "forecast_totals": {"kwh": total, "cost_inr": round(total * tariff, 2), "co2_kg": total * factor},
            "forecast_issued": issued.isoformat() if forecast_series else None, "actions": action_rows,
            "savings": {k: round(sum(a[k] for a in action_rows), 3) for k in ("measured_kwh", "measured_inr", "measured_co2_kg")},
            "history": {"first": first.isoformat() if first else None, "last": last.isoformat() if last else None,
                        "days": round((last - first).total_seconds() / 86400, 1) if first and last else 0},
            "checklist": checklist}


@router.post("/api/account/workspace")
def save_setup(body: Setup, revision: int, owner=Depends(confirmed)):
    setup = validate_setup(body)
    with transaction(True) as db:
        previous = db.execute("SELECT setup FROM analyst_accounts WHERE campus_id=?", (owner,)).fetchone()
        changed = db.execute("UPDATE analyst_accounts SET campus=?,setup=?,revision=revision+1 WHERE campus_id=? AND revision=?",
                             (body.campus.strip(),setup,owner,revision)).rowcount
        if changed:
            live.initialize(db)
            rates.on_edit(db, owner, revision + 1, json.loads(previous["setup"]), json.loads(setup), live.now())
            allowed=live.rooms(json.loads(setup))
            for device in list(db.execute("SELECT room FROM campus_devices WHERE owner=?",(owner,))):
                if device[0] not in allowed:
                    db.execute("DELETE FROM campus_devices WHERE owner=? AND room=?",(owner,device[0]))
        if not changed: raise HTTPException(409,"Campus data changed. Reload before editing again.")
    return {"saved":True}


# ---------------------------------------------------------------- recorded switch-offs and measured savings

ACTION_TABLE = """CREATE TABLE IF NOT EXISTS campus_actions (id TEXT PRIMARY KEY, owner TEXT NOT NULL, room TEXT NOT NULL,
    decided TEXT NOT NULL, decision TEXT NOT NULL, equipment TEXT NOT NULL, kw_before REAL NOT NULL, idle_kw REAL NOT NULL,
    until TEXT NOT NULL, note TEXT, interval_end TEXT)"""
MEASURE_HOURS = 4


def account_actions(db, owner):
    db.execute(ACTION_TABLE)
    return [dict(r) for r in db.execute("SELECT * FROM campus_actions WHERE owner=? ORDER BY decided DESC", (owner,))]


def measure_actions(actions, readings, rooms, tariff, factor, *, as_of=None, slots=None):
    """Signed meter change relative to the pre-action reading, over whole intervals only."""
    out = []
    next_switch = {}
    now = as_of or live.now()
    step = account_model.STEP
    meter = {(r["room"], datetime.fromisoformat(r["interval_end"])): float(r["kw"]) for r in readings}
    for a in actions:  # newest first
        start, until = datetime.fromisoformat(a["decided"]), datetime.fromisoformat(a["until"])
        room = a["room"]
        interval = a.get("interval_end")
        if not interval:
            # Older decisions only recorded the decision time. Use the latest eligible meter interval.
            previous = next((datetime.fromisoformat(r["interval_end"]) for r in readings
                             if r["room"] == room and start - FRESH <= datetime.fromisoformat(r["interval_end"]) <= start), None)
            interval = previous.astimezone(timezone.utc).isoformat() if previous else None
        changes = []
        expected = due = 0
        if a["decision"] == "switched_off":
            until = min(until, next_switch.get(room, until))
            next_switch[room] = start
            # A reading represents the preceding 15 minutes. A partial first
            # interval cannot be attributed to this action, even fractionally.
            boundary = start.replace(minute=start.minute // 15 * 15, second=0, microsecond=0)
            if boundary < start:
                boundary += step
            expected = max(0, (until - boundary) // step)
            due = max(0, (min(now, until) - boundary) // step)
            for index in range(1, due + 1):
                value = meter.get((room, boundary + index * step))
                if slots is not None:
                    slots.append((a["id"], room, boundary + index * step, a["kw_before"], value))
                if value is not None:
                    changes.append((a["kw_before"] - value) * 0.25)
        kwh = math.fsum(changes)
        missing = due - len(changes)
        done = now >= until
        status = ("Dismissed" if a["decision"] == "dismissed" else
                  "No full intervals" if not expected else
                  "No follow-up readings" if done and not changes else
                  "Incomplete" if done and missing else "Measured" if done else
                  "Measuring" if changes else "Waiting for the next reading")
        out.append({**a, "interval_end": interval, "until": until.isoformat(),
                    "equipment": json.loads(a["equipment"]), "name": rooms.get(room, {}).get("name", room),
                    "intervals": len(changes), "expected_intervals": expected, "missing_intervals": missing,
                    "measured_kwh": round(kwh, 3), "measured_inr": round(kwh * tariff, 2),
                    "measured_co2_kg": round(kwh * factor, 3), "status": status})
    return out


def _measurement_end(decided, tables, room, zone):
    """Stop at the actual next class start, including non-quarter hours and midnight."""
    until = decided + timedelta(hours=MEASURE_HOURS)
    day = decided.astimezone(zone).date()
    for date_ in (day, day + timedelta(days=1)):
        if closed_day(tables, date_):
            continue
        for block in tables.get("timetable", []):
            if (block["room"] != room or block["weekday"].title() != date_.strftime("%A")
                    or (block.get("effective_from") or "") > date_.isoformat()):
                continue
            start = datetime.combine(date_, time.fromisoformat(block["start"]), zone).astimezone(timezone.utc)
            if decided < start < until:
                until = start
    return until


class ActionBody(BaseModel):
    room: str = Field(min_length=1, max_length=80)
    decision: str = Field(pattern="^(switched_off|dismissed)$")
    interval_end: AwareDatetime
    reading_revision: str = Field(pattern=r"^[0-9a-f]{64}$")
    equipment: list[str] = Field(default_factory=list, max_length=50)
    note: str = Field(default="", max_length=300)


@router.post("/api/account/actions")
def record_action(body: ActionBody, owner=Depends(analyst)):
    """Record that someone switched off a flagged room's equipment (or that the flag is not waste)."""
    # Re-read and validate evidence in the same transaction as the insert. This
    # also avoids weather requests and model training while a write lock is held.
    with transaction(True) as db:
        setup, revision, tables, signals, _, latest = _campus_data(db, owner)
        zone = campus_zone(setup["timezone"])
        decided = live.now()
        flags = _current_flags(tables, latest, signals, zone, setup.get("occupancy_mode", "timetable"), revision, decided)
        flag = next((f for f in flags if f["room"] == body.room), None)
        if (not flag or flag["interval_end_utc"] != body.interval_end.astimezone(timezone.utc).isoformat()
                or flag["reading_revision"] != body.reading_revision):
            raise HTTPException(409, "This reading or its evidence changed. Review the current flag and try again.")
        equipment = []
        if body.decision == "switched_off":
            equipment = [item["equipment"] for item in flag["switch_off"]]
            if not equipment or sorted(body.equipment) != sorted(equipment):
                raise HTTPException(409, "Review the current list of switchable equipment before recording a switch-off.")
        room = next(r for r in tables["rooms"] if r["room"] == body.room)
        idle = idle_kw(room, tables.get("equipment", []))
        until = _measurement_end(decided, tables, body.room, zone)
        db.execute(ACTION_TABLE)
        if "interval_end" not in {r["name"] for r in db.execute("PRAGMA table_info(campus_actions)")}:
            db.execute("ALTER TABLE campus_actions ADD COLUMN interval_end TEXT")
        if db.execute("SELECT 1 FROM campus_actions WHERE owner=? AND room=? AND interval_end=?",
                      (owner, body.room, flag["interval_end_utc"])).fetchone():
            raise HTTPException(409, "A decision is already recorded for this reading.")
        db.execute("INSERT INTO campus_actions VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                   (uuid.uuid4().hex, owner, body.room, decided.isoformat(), body.decision, json.dumps(equipment),
                    flag["kw"], idle, until.isoformat(), body.note.strip() or None, flag["interval_end_utc"]))
    return {"recorded": True, "room": body.room, "decision": body.decision, "measure_until": until.isoformat()}
