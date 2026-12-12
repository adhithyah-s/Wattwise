"""Self-service analyst accounts with one private campus dataset per owner."""
import csv
import io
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
    "rooms": "room,name,type,capacity,idle_kw",
    "equipment": "room,equipment,category,rated_kw,current_kw,state,essential,shutdown_permitted",
    "timetable": "room,weekday,start,end,department,semester,section,subject,effective_from?",
    "calendar": "date,event,type",
    "readings": "room,interval_end,kw,occupants?,temperature_c?",
    "weather": "forecast_time,temperature_c",
}
LABELS = {"rooms":"Rooms", "equipment":"Equipment inventory", "timetable":"Class timetable",
          "calendar":"Academic calendar", "readings":"Meter and occupancy readings", "weather":"Weather forecast"}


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
    return auth.issue_session({"campus_id":identity,"name":body.name.strip(),"role":auth.ANALYST_ROLE}, response, request)


def analyst(request: Request):
    session = auth.require_account(request)
    if session["role"] != auth.ANALYST_ROLE:
        raise HTTPException(403,"An analysis account is required.")
    return session["campus_id"]


@router.post("/api/account/devices/key")
def device_key(room: str, owner=Depends(analyst)):
    return live.connect(owner,room)


@router.post("/api/campus/readings")
def sensor_reading(body: live.Sample, request: Request):
    return live.receive(request.headers.get("X-Device-Key",""),body)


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
    recent_counts = {s["room"]:s for s in signals if s["signal"]=="Occupancy (people)"}
    for room, r in latest.items():
        start = (datetime.fromisoformat(r["interval_end"]) - timedelta(minutes=15)).astimezone(zone)
        excess = float(r["kw"]) - float(rooms[room]["idle_kw"])
        slots = [s for s in tables.get("timetable",[]) if s["room"] == room
                 and (s.get("effective_from") or "") <= start.date().isoformat()]
        scheduled = any(s["weekday"].title() == start.strftime("%A") and
                        time.fromisoformat(s["start"]) <= start.time() < time.fromisoformat(s["end"]) for s in slots)
        if datetime.fromisoformat(r["interval_end"]) < live.now()-timedelta(minutes=30): continue
        count = recent_counts.get(room,{})
        if slots and not scheduled and count.get("value") == "0" and count["last_reading"] and datetime.fromisoformat(count["last_reading"]) >= datetime.fromisoformat(r["interval_end"]) and excess > 0.15:
            flags.append({"room":room,"interval_end":r["interval_end"],"excess_kw":round(excess,3),
                          "potential_kwh":round(excess*0.25,3)})
    return {"signals":signals,"devices":devices,"current_weather":online.get("current") or setup.get("outdoor_weather"),
            "weather_failed":failed,"setup":setup,"revision":row["revision"],"tables":tables,"forecast":projection,"flags":flags,"kwh":kwh,"cost":kwh*setup["tariff"],
            "co2":kwh*setup["emissions"]}


@router.post("/api/account/workspace")
def save_setup(body: Setup, revision: int, owner=Depends(analyst)):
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
