"""Self-service analyst accounts with one private campus dataset per owner."""
import csv
import hashlib
import io
import time as systime
import json
import math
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
from pydantic import BaseModel, Field

from . import auth, live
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
                if kind == "rooms":
                    if room in rooms: raise ValueError("duplicate room ID")
                    rooms[room] = int(row["capacity"])
                if kind == "equipment":
                    if any(row[k].lower() not in ("true","false") for k in ("essential","shutdown_permitted")):
                        raise ValueError("use true or false for equipment permissions")
                    if row["essential"].lower()==row["shutdown_permitted"].lower()=="true":
                        raise ValueError("essential equipment must be protected")
                if kind == "timetable":
                    if row["weekday"].title() not in "Monday Tuesday Wednesday Thursday Friday Saturday Sunday".split():
                        raise ValueError("use a full weekday name")
                    if time.fromisoformat(row["end"]) <= time.fromisoformat(row["start"]):
                        raise ValueError("end must follow start")
                for field in ("date","effective_from"):
                    if row.get(field): date.fromisoformat(row[field])
                if kind in ("readings","weather"):
                    stamp = datetime.fromisoformat(row["interval_end" if kind=="readings" else "forecast_time"])
                    if stamp.utcoffset() is None: raise ValueError("include the time zone offset")
                    if kind == "readings":
                        if stamp.minute % 15 or stamp.second or stamp.microsecond: raise ValueError("use a 15-minute interval end")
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
    result = auth.issue_session({"campus_id":identity,"name":body.name.strip(),"role":auth.ANALYST_ROLE}, response, request)
    # The password was just typed, so the new account can make keys and changes for the next few minutes.
    token = response.headers.get("set-cookie","").split(auth.COOKIE + "=",1)[1].split(";",1)[0]
    with transaction(True) as db: grant(db, hashlib.sha256(token.encode()).hexdigest())
    return result


def analyst(request: Request):
    session = auth.require_account(request)
    if session["role"] != auth.ANALYST_ROLE:
        raise HTTPException(403,"An analysis account is required.")
    return session["campus_id"]


# Every change or deletion of campus data needs the password, typed in the last 10 minutes of this session.
CONFIRM_WINDOW = timedelta(minutes=10)
CONFIRM_TABLE = "CREATE TABLE IF NOT EXISTS session_confirmed (token TEXT PRIMARY KEY, until TEXT NOT NULL)"


def grant(db, token):
    db.execute(CONFIRM_TABLE)
    until = auth.now() + CONFIRM_WINDOW
    db.execute("INSERT OR REPLACE INTO session_confirmed VALUES (?,?)", (token, until.isoformat()))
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
        for table in ("campus_devices", "campus_samples", "campus_manual"):
            db.execute(f"DELETE FROM {table} WHERE owner=?", (owner,))
        db.execute("DELETE FROM sessions WHERE campus_id=?", (owner,))
        db.execute("DELETE FROM analyst_accounts WHERE campus_id=?", (owner,))
    response.delete_cookie(auth.COOKIE, path="/")
    return {"deleted": True}


@router.post("/api/campus/readings")
def sensor_reading(body: live.Sample, request: Request):
    return live.receive(request.headers.get("X-Device-Key",""),body)


class RoomCount(BaseModel):
    room: str = Field(min_length=1, max_length=80)
    occupants: int = Field(ge=0, le=100000, strict=True)
    kw: float | None = Field(default=None, ge=0, le=100000, allow_inf_nan=False)


@router.post("/api/account/rooms/count")
def set_count(body: RoomCount, owner=Depends(confirmed)):
    return live.manual(owner, body.room, body.occupants, body.kw)


@router.get("/api/account/workspace")
def workspace(owner=Depends(analyst)):
    with transaction() as db:
        row = db.execute("SELECT setup,revision FROM analyst_accounts WHERE campus_id=?", (owner,)).fetchone()
    setup = json.loads(row["setup"])
    tables = {k:list(csv.DictReader(io.StringIO(v.strip().lstrip("\ufeff")))) for k,v in setup["datasets"].items()}
    with transaction() as db:
        combined,signals,devices = live.merged_readings(db,owner,setup,tables.get("readings",[]))
    tables["readings"] = combined
    readings = [r for r in combined if r.get("kw") not in (None,"")]
    weather_key = live.location(setup)
    online,failed = live.weather(weather_key) if weather_key else ({},False)
    if online.get("forecast"): tables["weather"] = online["forecast"]
    kwh = sum(float(r["kw"])*0.25 for r in readings)
    zone = campus_zone(setup["timezone"])
    projection, flags = [], []
    rooms = {r["room"]:r for r in tables["rooms"]}
    latest = {}
    ordered = sorted(readings, key=lambda r: datetime.fromisoformat(r["interval_end"]))
    for r in ordered:
        latest[r["room"]] = r
    if ordered:
        issued = datetime.fromisoformat(ordered[-1]["interval_end"])
        for r in ordered:
            target = datetime.fromisoformat(r["interval_end"]) + timedelta(days=7)
            if issued < target <= issued + timedelta(days=1):
                projection.append({"room":r["room"],"interval_end":target.isoformat(),"baseline_kw":r["kw"]})
    mode = setup.get("occupancy_mode", "timetable")
    equipment = tables.get("equipment", [])
    recent_counts = {s["room"]:s for s in signals if s["signal"]=="Occupancy (people)"}
    for room, r in latest.items():
        end = datetime.fromisoformat(r["interval_end"])
        start = (end - timedelta(minutes=15)).astimezone(zone)
        excess = float(r["kw"]) - idle_kw(rooms[room], equipment)
        has_schedule = any(s["room"] == room for s in tables.get("timetable",[]))
        expected_use = in_class(tables, room, start) and not closed_day(tables, start.date())
        if end < live.now()-FRESH: continue
        count = recent_counts.get(room,{})
        measured = count.get("last_reading") and datetime.fromisoformat(count["last_reading"]) >= end
        if measured:
            empty, source = count["value"] == "0", count["source"]
        elif mode == "timetable":
            empty, source = estimate(tables, rooms[room], start)[0] == 0, "Timetable estimate"
        else:
            empty = False
        # A measured empty room counts even without a schedule; an estimate needs the schedule to mean anything.
        if (has_schedule or measured) and not expected_use and empty and excess > 0.15:
            flags.append({"room":room,"interval_end":r["interval_end"],"excess_kw":round(excess,3),
                          "potential_kwh":round(excess*0.25,3),"occupancy_source":source})
    # Without a fresh measured count, show the timetable estimate so every room has a number.
    if mode == "timetable":
        local = live.now().astimezone(zone)
        for signal in signals:
            if signal["signal"] != "Occupancy (people)" or signal["room"] not in rooms: continue
            if signal["last_reading"] and datetime.fromisoformat(signal["last_reading"]) >= live.now()-FRESH: continue
            people, basis = estimate(tables, rooms[signal["room"]], local)
            signal.update(value=str(people), last_reading=local.isoformat(), received=None,
                          source="Timetable estimate", basis=basis)
    extra = insights(tables, setup, signals, readings, latest, projection, flags, zone, mode, devices)
    return {"signals":signals,"devices":devices,"current_weather":online.get("current") or setup.get("outdoor_weather"),
            "weather_failed":failed,"setup":{**setup,"occupancy_mode":mode},"revision":row["revision"],"tables":tables,"forecast":projection,"flags":flags,"kwh":kwh,"cost":kwh*setup["tariff"],
            "co2":kwh*setup["emissions"], **extra}


def switchable(equipment, room):
    """Running equipment in the room that may be switched off, largest first."""
    items = [e for e in equipment if e["room"] == room and e["shutdown_permitted"].lower() == "true"
             and e["essential"].lower() != "true" and e.get("state", "on").lower() != "off"]
    return sorted(({"equipment": e["equipment"], "kw": float(e["current_kw"])} for e in items), key=lambda e: -e["kw"])


def suggestion(items, excess):
    picked, total = [], 0.0
    for item in items:
        if total >= excess - 0.05: break
        picked.append(item); total += item["kw"]
    return picked


def insights(tables, setup, signals, readings, latest, projection, flags, zone, mode, devices):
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
        occupants = int(count["value"]) if count.get("value") not in (None, "") else None
        kw = float(r["kw"]) if fresh else None
        if kw is None: status = "No power reading"
        elif any(f["room"] == key for f in flags): status = "Wasting power"
        elif occupants: status = "In use"
        elif occupants is None: status = "No people count"
        elif kw - idle <= 0.15: status = "Empty, idle"
        elif in_class(tables, key, local) and not closed: status = "Class time"
        else: status = "Check: no schedule"
        rooms_now.append({"room": key, "name": room["name"], "type": room["type"], "capacity": int(room["capacity"]),
                          "idle_kw": round(idle, 3), "kw": kw, "kw_time": r["interval_end"] if r else None,
                          "occupants": occupants, "occupancy_source": count.get("source"), "basis": count.get("basis"),
                          "class_now": in_class(tables, key, local) and not closed, "closed_day": closed,
                          "has_schedule": key in scheduled_rooms, "device": key in devices, "status": status})
    for flag in flags:
        excess = flag["excess_kw"]
        options = switchable(equipment, flag["room"])
        flag.update(name=rooms[flag["room"]]["name"], potential_inr=round(flag["potential_kwh"] * tariff, 2),
                    potential_co2_kg=round(flag["potential_kwh"] * factor, 3), hourly_inr=round(excess * tariff, 2),
                    idle_kw=round(idle_kw(rooms[flag["room"]], equipment), 3), switch_off=suggestion(options, excess))
    # Past week: intervals outside the schedule (or on closed days) when the room was empty but above idle.
    waste = {key: {"room": key, "name": room["name"], "kwh": 0.0, "intervals": 0, "last": None} for key, room in rooms.items()}
    since = now - timedelta(days=7)
    for r in readings:
        end = datetime.fromisoformat(r["interval_end"])
        if end < since or end > now or r["room"] not in rooms: continue
        start = (end - timedelta(minutes=15)).astimezone(zone)
        if in_class(tables, r["room"], start) and not closed_day(tables, start.date()): continue
        if r.get("occupants") not in (None, ""): empty = int(float(r["occupants"])) == 0
        elif mode == "timetable" and r["room"] in scheduled_rooms: empty = True
        else: continue
        excess = float(r["kw"]) - idle_kw(rooms[r["room"]], equipment)
        if empty and excess > 0.15:
            w = waste[r["room"]]
            w["kwh"] += excess * 0.25; w["intervals"] += 1
            w["last"] = max(w["last"] or "", end.astimezone(timezone.utc).isoformat())
    for w in waste.values():
        w.update(kwh=round(w["kwh"], 3), hours=w["intervals"] / 4, inr=round(w["kwh"] * tariff, 2), co2_kg=round(w["kwh"] * factor, 3))
    # Forecast: per-room totals for the next 24 h and a campus series for the chart.
    per_room, series = {}, {}
    for p in projection:
        kw = float(p["baseline_kw"])
        item = per_room.setdefault(p["room"], {"room": p["room"], "name": rooms[p["room"]]["name"], "slots": 0, "kwh": 0.0,
                                               "peak_kw": 0.0, "peak_time": None})
        item["slots"] += 1; item["kwh"] += kw * 0.25
        if kw > item["peak_kw"]: item["peak_kw"], item["peak_time"] = kw, p["interval_end"]
        stamp = datetime.fromisoformat(p["interval_end"]).astimezone(timezone.utc).isoformat()
        series[stamp] = series.get(stamp, 0.0) + kw
    forecast_rooms = []
    for key, room in rooms.items():
        item = per_room.get(key, {"room": key, "name": room["name"], "slots": 0, "kwh": 0.0, "peak_kw": None, "peak_time": None})
        item["kwh"] = round(item["kwh"], 3)
        item["cost_inr"] = round(item["kwh"] * tariff, 2)
        forecast_rooms.append(item)
    first = min((datetime.fromisoformat(r["interval_end"]) for r in readings), default=None)
    last = max((datetime.fromisoformat(r["interval_end"]) for r in readings), default=None)
    checklist = [
        {"key": "rooms", "done": bool(rooms), "label": "Add your rooms"},
        {"key": "schedule", "done": bool(scheduled_rooms), "label": "Add a class schedule so empty, out-of-hours rooms can be spotted"},
        {"key": "equipment", "done": bool(equipment), "label": "List equipment so WattWise knows what can be switched off"},
        {"key": "power", "done": any(r["kw"] is not None for r in rooms_now),
         "label": "Send a power reading (room key, readings CSV, or a kW value with Set count now)"},
        {"key": "history", "done": bool(first and last and last - first >= timedelta(days=7)),
         "label": "Collect a week of readings to unlock the 24-hour forecast"},
        {"key": "weather", "done": bool(live.location(setup) or setup.get("outdoor_weather")), "label": "Set your campus location for live weather"},
    ]
    return {"rooms_now": rooms_now, "waste_week": sorted(waste.values(), key=lambda w: -w["kwh"]),
            "forecast_rooms": forecast_rooms,
            "forecast_series": [{"time": t, "baseline": round(v, 3)} for t, v in sorted(series.items())],
            "history": {"first": first.isoformat() if first else None, "last": last.isoformat() if last else None,
                        "days": round((last - first).total_seconds() / 86400, 1) if first and last else 0},
            "checklist": checklist}


@router.post("/api/account/workspace")
def save_setup(body: Setup, revision: int, owner=Depends(confirmed)):
    setup = validate_setup(body)
    with transaction(True) as db:
        changed = db.execute("UPDATE analyst_accounts SET campus=?,setup=?,revision=revision+1 WHERE campus_id=? AND revision=?",
                             (body.campus.strip(),setup,owner,revision)).rowcount
        if changed:
            live.initialize(db)
            allowed=live.rooms(json.loads(setup))
            for device in list(db.execute("SELECT room FROM campus_devices WHERE owner=?",(owner,))):
                if device[0] not in allowed:
                    db.execute("DELETE FROM campus_devices WHERE owner=? AND room=?",(owner,device[0]))
        if not changed: raise HTTPException(409,"Campus data changed. Reload before editing again.")
    return {"saved":True}
