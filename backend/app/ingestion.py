"""Meter and occupancy ingestion for real devices (ESP32, building meters, CSV exports).

- Authenticated per device (X-Device-Key, stored as SHA-256 in config/devices.json) or by an admin session.
- A device may only write rows for the rooms it is registered to.
- Every row is validated for units and ranges. Bad rows are quarantined with a reason, never silently dropped.
- Idempotent: resending the same row is reported as a duplicate. A different value for an existing
  (room, interval) is quarantined as a conflict rather than overwriting.
- Late and out-of-order rows are accepted.
- Privacy: only aggregate occupant counts per room and interval are accepted. Any extra field (for example a
  MAC address or person identifier) rejects the row.
"""
import csv
import hashlib
import hmac
import io
import json
import os
from datetime import datetime, timedelta, timezone
from statistics import median

from .simulator import IST, ROOMS
from .storage import ROOT

FIELDS = {"room", "interval_end", "kw", "occupants", "temperature_c"}
MAX_ROWS = 5000


def devices():
    path = os.getenv("WATTWISE_DEVICES_FILE", str(ROOT / "config" / "devices.json"))
    try:
        with open(path, encoding="utf-8") as stream:
            return {d["device_id"]: d for d in json.load(stream)["devices"] if d.get("active", True)}
    except FileNotFoundError:
        return {}


def device_for_key(key):
    if not key:
        return None
    digest = hashlib.sha256(key.encode()).hexdigest()
    for device in devices().values():
        if hmac.compare_digest(device["key_sha256"], digest):
            return device
    return None


def parse(body: bytes, content_type: str):
    text = body.decode("utf-8-sig")
    if "csv" in content_type:
        reader = csv.DictReader(io.StringIO(text))
        return [dict(r) for r in reader]
    data = json.loads(text)
    return data["readings"] if isinstance(data, dict) else data


def validate(row, allowed_rooms, now):
    """Return (clean_row, None) or (None, reason)."""
    if not isinstance(row, dict):
        return None, "Row is not an object"
    extra = set(row) - FIELDS
    if extra:
        return None, "Unexpected fields. Only aggregate room readings are accepted"
    room = str(row.get("room", "")).strip()
    if room not in ROOMS:
        return None, "Unknown room"
    if allowed_rooms is not None and room not in allowed_rooms:
        return None, "Device is not registered for this room"
    try:
        t = datetime.fromisoformat(str(row.get("interval_end", "")).strip())
    except ValueError:
        return None, "interval_end is not an ISO 8601 timestamp"
    if t.tzinfo is None:
        return None, "interval_end must include a timezone offset (e.g. +05:30)"
    t = t.astimezone(IST)
    if t.minute % 15 or t.second or t.microsecond:
        return None, "interval_end must fall on a 15-minute boundary"
    if t > now + timedelta(minutes=5):
        return None, "interval_end is in the future"
    try:
        kw = float(row.get("kw"))
    except (TypeError, ValueError):
        return None, "kw must be a number (average kW over the interval)"
    rated = sum(d["kw"] for d in ROOMS[room]["equipment"])
    if not 0 <= kw <= rated * 1.5 + 1:
        return None, f"Power outside 0–{rated * 1.5 + 1:.1f} kW for this room"
    occupants = row.get("occupants")
    if occupants in (None, ""):
        occupants = None
    else:
        try:
            occupants = int(occupants)
        except (TypeError, ValueError):
            return None, "occupants must be a whole number (aggregate count)"
        if not 0 <= occupants <= ROOMS[room]["capacity"]:
            return None, "Occupants outside room capacity"
    temperature = row.get("temperature_c")
    if temperature in (None, ""):
        temperature = None
    else:
        try:
            temperature = float(temperature)
        except (TypeError, ValueError):
            return None, "temperature_c must be a number"
        if not -10 <= temperature <= 60:
            return None, "temperature_c outside -10–60 °C"
    return {"room": room, "interval_end": t.isoformat(), "kw": round(kw, 4), "occupants": occupants,
            "temperature_c": temperature}, None


def ingest(db, rows, source, allowed_rooms=None, now=None):
    now = now or datetime.now(timezone.utc).astimezone(IST)
    if len(rows) > MAX_ROWS:
        raise ValueError(f"Batch too large: {len(rows)} rows (max {MAX_ROWS})")
    received = now.isoformat()
    summary = {"received": len(rows), "accepted": 0, "duplicates": 0, "quarantined": 0, "reasons": {}}
    for index, raw in enumerate(rows):
        clean, reason = validate(raw, allowed_rooms, now)
        if clean:
            existing = db.execute("SELECT kw, occupants, temperature_c FROM measurements WHERE room=? AND interval_end=?",
                                  (clean["room"], clean["interval_end"])).fetchone()
            if existing:
                if (existing[0], existing[1], existing[2]) == (clean["kw"], clean["occupants"], clean["temperature_c"]):
                    summary["duplicates"] += 1
                    continue
                reason = "Conflicts with an existing reading for this room and interval"
            else:
                db.execute("INSERT INTO measurements VALUES (?,?,?,?,?,?,?)",
                           (clean["room"], clean["interval_end"], clean["kw"], clean["occupants"], clean["temperature_c"],
                            source, received))
                summary["accepted"] += 1
                continue
        summary["quarantined"] += 1
        summary["reasons"][reason] = summary["reasons"].get(reason, 0) + 1
        room = str(raw.get("room", "")).strip() if isinstance(raw, dict) else ""
        db.execute("INSERT INTO quarantine VALUES (?,?,?,?,?,?)",
                   (received, source, index, room if room in ROOMS else "", None, reason))
    summary["retention"] = purge(db, now)
    return summary


RETENTION_DAYS = int(os.getenv("WATTWISE_RETENTION_DAYS", "400"))


def purge(db, now=None, days=None):
    """Retention: delete raw ingested readings and quarantine records older than the retention window.
    Runs on every ingest batch, so stored operational data never outlives the documented period."""
    now = now or datetime.now(timezone.utc).astimezone(IST)
    cutoff = (now - timedelta(days=RETENTION_DAYS if days is None else days)).isoformat()
    removed = db.execute("DELETE FROM measurements WHERE interval_end < ?", (cutoff,)).rowcount
    removed += db.execute("DELETE FROM quarantine WHERE received < ?", (cutoff,)).rowcount
    return {"cutoff": cutoff, "removed": removed, "retention_days": RETENTION_DAYS if days is None else days}


def redact_legacy(db):
    # Older versions echoed arbitrary values in the room and reason as well
    # as the raw payload. Keep counts and trusted room codes for diagnostics.
    known = ",".join("?" for _ in ROOMS)
    db.execute(f"""UPDATE quarantine SET raw=NULL, reason='Legacy rejection (details removed)',
                   room=CASE WHEN room IN ({known}) THEN room ELSE '' END WHERE raw IS NOT NULL""",
               tuple(ROOMS))


def quality(db):
    """Data-quality report over ingested measurements."""
    report = []
    for key, room in ROOMS.items():
        rows = db.execute("SELECT interval_end, kw, occupants FROM measurements WHERE room=? ORDER BY interval_end",
                          (key,)).fetchall()
        q = dict(db.execute("SELECT CASE WHEN raw IS NULL THEN reason ELSE 'Legacy rejection' END, COUNT(*) FROM quarantine WHERE room=? GROUP BY 1", (key,)).fetchall())
        if not rows and not q:
            continue
        times = [datetime.fromisoformat(r[0]) for r in rows]
        expected = int((times[-1] - times[0]).total_seconds() // 900) + 1 if times else 0
        values = [r[1] for r in rows]
        flat, run_len = 0, 1
        for a, b in zip(values, values[1:]):
            run_len = run_len + 1 if a == b and a > 0 else 1
            if run_len == 8:
                flat += 1
        outliers = []
        if len(values) >= 8:
            mid = median(values)
            mad = median(abs(v - mid) for v in values) or 0.05
            outliers = [rows[i][0] for i, v in enumerate(values) if abs(v - mid) / (1.4826 * mad) > 6]
        report.append({"room": key, "name": room["name"], "rows": len(rows),
                       "first": rows[0][0] if rows else None, "last": rows[-1][0] if rows else None,
                       "missing_intervals": max(0, expected - len(rows)), "flatline_runs": flat,
                       "outliers": outliers[:20], "outlier_count": len(outliers),
                       "missing_occupancy": sum(r[2] is None for r in rows), "quarantined": q})
    totals = db.execute("SELECT COUNT(*) FROM measurements").fetchone()[0]
    recent = [{"received": received, "source": source, "row": index, "room": room if room in ROOMS else "",
               "reason": reason}
              for received, source, index, room, reason in db.execute("""
                  SELECT received, source, row_index, room,
                         CASE WHEN raw IS NULL THEN reason ELSE 'Legacy rejection' END
                  FROM quarantine ORDER BY rowid DESC LIMIT 25""")]
    return {"measurements": totals, "rooms": report, "recent_quarantine": recent,
            "checks": ["15-minute alignment and timezone", "unit ranges per room (kW, people, °C)",
                       "duplicates and conflicting resends", "gaps between first and last reading",
                       "flatlines (8+ identical non-zero intervals)", "outliers (robust z-score > 6)",
                       "privacy: aggregate counts only, extra fields rejected"]}
