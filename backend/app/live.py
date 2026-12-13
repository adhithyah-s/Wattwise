"""Account-scoped sensor connections and cached campus weather."""
import asyncio
import csv
import hashlib
import io
import json
import logging
import os
import secrets
from datetime import datetime, timedelta, timezone

import httpx
from fastapi import HTTPException
from pydantic import AwareDatetime, BaseModel, Field

from .storage import transaction

DDL = (
    """CREATE TABLE IF NOT EXISTS campus_devices (owner TEXT,room TEXT,digest TEXT UNIQUE,
       PRIMARY KEY(owner,room))""",
    """CREATE TABLE IF NOT EXISTS campus_samples (owner TEXT,room TEXT,stamp TEXT,
       kw REAL,occupants INTEGER,kw_received TEXT,occupants_received TEXT,PRIMARY KEY(owner,room,stamp))""",
    """CREATE TABLE IF NOT EXISTS campus_manual (owner TEXT,room TEXT,stamp TEXT,
       kw REAL,occupants INTEGER,entered TEXT,PRIMARY KEY(owner,room,stamp))""",
    """CREATE TABLE IF NOT EXISTS campus_weather (location TEXT PRIMARY KEY,checked TEXT,
       payload TEXT,failed INTEGER)""",
)


def initialize(db):
    for ddl in DDL:
        db.execute(ddl)


def now():
    return datetime.now(timezone.utc)


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def rooms(setup):
    return {r["room"] for r in csv.DictReader(io.StringIO(setup["datasets"]["rooms"].strip().lstrip("\ufeff")))}


def check_capacity(setup, room, occupants):
    rows = csv.DictReader(io.StringIO(setup["datasets"]["rooms"].strip().lstrip("\ufeff")))
    capacity = next((int(r["capacity"]) for r in rows if r["room"] == room), None)
    if capacity is None:
        raise HTTPException(404, "Unknown room.")
    if occupants is not None and occupants > capacity:
        raise HTTPException(422, "Occupants exceed room capacity. Check the count or update the room.")


class Sample(BaseModel):
    interval_end: AwareDatetime
    kw: float | None = Field(default=None,ge=0,allow_inf_nan=False)
    occupants: int | None = Field(default=None,ge=0,strict=True)


def connect(owner,room):
    token = secrets.token_urlsafe(32)
    with transaction(True) as db:
        initialize(db)
        setup = json.loads(db.execute("SELECT setup FROM analyst_accounts WHERE campus_id=?",(owner,)).fetchone()[0])
        if room not in rooms(setup): raise HTTPException(404,"Unknown room.")
        db.execute("""INSERT INTO campus_devices VALUES (?,?,?)
                   ON CONFLICT(owner,room) DO UPDATE SET digest=excluded.digest""",(owner,room,digest(token)))
    return {"key":token}


def receive(key, sample):
    with transaction(True) as db:
        initialize(db)
        device=db.execute("SELECT owner,room FROM campus_devices WHERE digest=?",(digest(key),)).fetchone()
        if not device: raise HTTPException(401,"Invalid room key.")
        if sample.occupants is not None:
            setup = json.loads(db.execute("SELECT setup FROM analyst_accounts WHERE campus_id=?", (device["owner"],)).fetchone()[0])
            check_capacity(setup, device["room"], sample.occupants)
        stamp=sample.interval_end.astimezone(timezone.utc)
        if sample.kw is None and sample.occupants is None:
            raise HTTPException(422,"Supply kw, occupants, or both.")
        if sample.kw is not None and (stamp.minute%15 or stamp.second or stamp.microsecond):
            raise HTTPException(422,"Meter readings require a 15-minute interval end.")
        if stamp>now(): raise HTTPException(422,"Reading time is in the future.")
        ident=(device["owner"],device["room"],stamp.isoformat())
        prev=db.execute("SELECT kw,occupants FROM campus_samples WHERE owner=? AND room=? AND stamp=?",ident).fetchone()
        if prev and any(v is not None and prev[k] is not None and v!=prev[k] for k,v in (("kw",sample.kw),("occupants",sample.occupants))):
            raise HTTPException(409,"Conflicting reading for this time.")
        received=now().isoformat()
        db.execute("""INSERT INTO campus_samples VALUES (?,?,?,?,?,?,?) ON CONFLICT(owner,room,stamp)
        DO UPDATE SET kw_received=coalesce(campus_samples.kw_received,excluded.kw_received),
       occupants_received=coalesce(campus_samples.occupants_received,excluded.occupants_received),kw=coalesce(campus_samples.kw,excluded.kw),occupants=coalesce(campus_samples.occupants,excluded.occupants)""",
                   (*ident,sample.kw,sample.occupants,received if sample.kw is not None else None,received if sample.occupants is not None else None))
    return {"accepted":True}


def manual(owner,room,occupants,kw=None):
    """A count typed on the dashboard. It replaces any earlier value for the same moment."""
    entered=now().replace(microsecond=0)
    with transaction(True) as db:
        initialize(db)
        setup=json.loads(db.execute("SELECT setup FROM analyst_accounts WHERE campus_id=?",(owner,)).fetchone()[0])
        check_capacity(setup, room, occupants)
        if kw is None:
            db.execute("""INSERT INTO campus_manual VALUES (?,?,?,?,?,?) ON CONFLICT(owner,room,stamp)
                DO UPDATE SET occupants=excluded.occupants,entered=excluded.entered""",
                       (owner,room,entered.isoformat(),None,occupants,entered.isoformat()))
        else:
            # A meter value typed now stands for the 15-minute interval that just ended; the count goes with it as one row.
            interval=entered.replace(minute=entered.minute//15*15,second=0)
            db.execute("""INSERT INTO campus_manual VALUES (?,?,?,?,?,?) ON CONFLICT(owner,room,stamp)
                DO UPDATE SET kw=excluded.kw,occupants=excluded.occupants,entered=excluded.entered""",
                       (owner,room,interval.isoformat(),kw,occupants,entered.isoformat()))
    return {"saved":True,"room":room,"occupants":occupants,"kw":kw,"time":entered.isoformat()}


def merged_readings(db,owner,setup,uploaded, *, include_sources=False):
    initialize(db)
    allowed=rooms(setup)
    records={}
    current_time = now()
    for row in uploaded:
        when = datetime.fromisoformat(row["interval_end"]).astimezone(timezone.utc)
        if when > current_time: continue  # Older imports may include future meter values.
        stamp=when.isoformat()
        records[row["room"],stamp]={**row,"source":"CSV","kw_source":"CSV","occupants_source":"CSV"}
    for row in db.execute("SELECT * FROM campus_samples WHERE owner=? ORDER BY stamp",(owner,)):
        if row["room"] not in allowed: continue
        key=(row["room"],row["stamp"])
        record=records.setdefault(key,{"room":key[0],"interval_end":key[1]})
        for field in ("kw","occupants"):
            if row[field] is not None:
                record[field]=str(row[field])
                record[field+"_received"]=row[field+"_received"]
                record[field+"_source"]="Device"
        record.update(source="Device",received=max(row["kw_received"] or "",row["occupants_received"] or ""))
    for row in db.execute("SELECT * FROM campus_manual WHERE owner=? ORDER BY stamp",(owner,)):
        if row["room"] not in allowed: continue
        key=(row["room"],row["stamp"])
        record=records.setdefault(key,{"room":key[0],"interval_end":key[1]})
        for field in ("kw","occupants"):
            if row[field] is not None:
                record[field]=str(row[field])
                record[field+"_received"]=row["entered"]
                record[field+"_source"]="Manual"
        record.update(source="Manual",received=row["entered"])
    ordered=sorted(records.values(),key=lambda r:datetime.fromisoformat(r["interval_end"]),reverse=True)
    current=[]
    latest={}
    for r in ordered:
        for field in ("kw","occupants"):
            if r.get(field) in (None,""): continue
            # A manually entered count is observed now, even with power for the last completed interval.
            stamp = r["occupants_received"] if field == "occupants" and r.get("occupants_source") == "Manual" else r["interval_end"]
            key = (r["room"],field)
            if key not in latest or datetime.fromisoformat(stamp) > datetime.fromisoformat(latest[key][0]):
                latest[key] = stamp, r
    for room in sorted(allowed):
        for field,label in (("kw","Meter (kW)"),("occupants","Occupancy (people)")):
            stamp,r=latest.get((room,field),(None,None))
            current.append({"room":room,"signal":label,"value":r[field] if r else None,
                "last_reading":stamp,"received":r.get(field+"_received") if r else None,
                "source":r.get(field+"_source","CSV") if r else None})
    devices=[r[0] for r in db.execute("SELECT room FROM campus_devices WHERE owner=?",(owner,))]
    for record in ordered:
        record.pop("kw_received", None)
        record.pop("occupants_received", None)
        if not include_sources:
            record.pop("kw_source", None)
            record.pop("occupants_source", None)
    return ordered,current,devices


def location(setup):
    item=setup.get("outdoor_weather") or {}
    if item.get("source")=="Open-Meteo" and all(item.get(k) is not None for k in ("latitude","longitude")):
        return f'{item["latitude"]:.5f},{item["longitude"]:.5f}'


def fetch_weather(params):
    key = os.environ.get("OPEN_METEO_API_KEY")
    if key:
        return httpx.get("https://customer-api.open-meteo.com/v1/forecast",
                         params={**params, "apikey": key}, timeout=8)
    return httpx.get("https://api.open-meteo.com/v1/forecast", params=params, timeout=8)


def weather(key):
    # Claim the refresh inside a short transaction. Provider I/O never holds a DB lock.
    # On the hosted build a parallel request may win the write (409); the cache is best effort, so carry on.
    try:
        with transaction(True) as db:
            initialize(db)
            prev=db.execute("SELECT * FROM campus_weather WHERE location=?",(key,)).fetchone()
            if prev and datetime.fromisoformat(prev["checked"]) > now()-timedelta(minutes=2 if prev["failed"] else 15):
                return json.loads(prev["payload"]),bool(prev["failed"])
            payload=json.loads(prev["payload"]) if prev else {}
            db.execute("""INSERT INTO campus_weather VALUES(?,?,?,?)
                   ON CONFLICT(location) DO UPDATE SET checked=excluded.checked, payload=excluded.payload, failed=excluded.failed""",(key,now().isoformat(),json.dumps(payload),1))
    except HTTPException as e:
        if e.status_code != 409: raise
        with transaction() as db:
            initialize(db)
            prev=db.execute("SELECT * FROM campus_weather WHERE location=?",(key,)).fetchone()
        return (json.loads(prev["payload"]),bool(prev["failed"])) if prev else ({},True)
    lat,lon=key.split(",")
    try:
        response=fetch_weather({"latitude":lat,"longitude":lon,
            "current":"temperature_2m,weather_code","hourly":"temperature_2m","forecast_hours":25,"timeformat":"unixtime"})
        response.raise_for_status()
        result=response.json()
        c=result["current"]
        def iso(stamp): return datetime.fromtimestamp(stamp,timezone.utc).isoformat()
        payload={"current":{"as_of":iso(c["time"]),"temperature_c":float(c["temperature_2m"]),
                 "weather_code":c["weather_code"],"source":"Open-Meteo","latitude":float(lat),"longitude":float(lon)},
                 "forecast":[{"forecast_time":iso(t),"temperature_c":v} for t,v in
                 zip(result["hourly"]["time"],result["hourly"]["temperature_2m"]) if t>c["time"] and v is not None][:24]}
    except (httpx.HTTPError,ValueError,TypeError,KeyError,OverflowError,OSError):
        return payload,True
    try:
        with transaction(True) as db:
            db.execute("UPDATE campus_weather SET payload=?,failed=0 WHERE location=?",(json.dumps(payload),key))
            if os.getenv("WATTWISE_HOSTED") != "1":
                from .weather_model import capture
                capture(db, key, now(), result["hourly"])
    except HTTPException as e:
        if e.status_code != 409: raise
    return payload,False


def refresh_all():
    with transaction() as db:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE name='analyst_accounts'").fetchone(): return
        locations={location(json.loads(r[0])) for r in db.execute("SELECT setup FROM analyst_accounts")}
    for key in locations-{None}: weather(key)


async def weather_worker():
    while True:
        try: await asyncio.to_thread(refresh_all)
        except Exception: logging.exception("Campus weather refresh failed")
        await asyncio.sleep(60)
