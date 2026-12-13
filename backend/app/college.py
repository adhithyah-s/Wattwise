"""Verified BMSIT&M timetable and calendar records, imported from the college's published PDFs.

Every record carries its source link, academic year, effective date and verification status.
Nothing here is generated: a class or date without an imported record is reported as unavailable.
"""
import json
import re
from datetime import date, datetime, timedelta
from functools import lru_cache

from .storage import ROOT

DATA = ROOT / "scenarios" / "bmsit"
PERIODS = {"I": (510, 565), "II": (565, 620), "III": (640, 695), "IV": (695, 750),
           "V": (805, 860), "VI": (860, 915), "VII": (915, 970)}
ORDER = list(PERIODS)
DAYS = {"MON": 0, "TUE": 1, "WED": 2, "THU": 3, "FRI": 4, "SAT": 5}
DAY_NAMES = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
# Entries that do not state a location on the sheet. They are listed but never counted as room occupancy.
ACTIVITY = re.compile(r"PLACEMENT|IIC|DEPARTMENT|DEPT|LIBRARY|SPORTS|CULTURAL|YOGA|NCMC|PROCTORING|MINI|PROJECT|\bMP\b|EVS|ESP|ENV",
                      re.I)


def hhmm(minute):
    return f"{minute // 60:02d}:{minute % 60:02d}"


@lru_cache(maxsize=1)
def sources():
    return json.loads((DATA / "sources.json").read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def timetable():
    rows = []
    for meta in sources()["timetables"]:
        section = None
        for line in (DATA / meta["file"]).read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            if line.startswith("@"):
                name, division, version, wef, room, page = line[1:].split("|")
                section = {"section": name, "division": division, "version": version, "effective_from": wef,
                           "home_room": room, "page": int(page)}
                continue
            day, cells = line.split(":", 1)
            for cell in filter(None, (c.strip() for c in cells.split(";"))):
                periods, subject = cell.split("=", 1)
                room = section["home_room"]
                if "@" in subject:
                    subject, room = (s.strip() for s in subject.split("@", 1))
                first, _, last = periods.partition("-")
                last = last or first
                start, end = PERIODS[first][0], PERIODS[last][1]
                kind = "activity" if ACTIVITY.search(subject) else ("lab" if "LAB" in subject.upper() else "class")
                rows.append({
                    "id": f"{meta['department']}-{meta['semester']}-{section['section']}-{day}-{first}",
                    "department": meta["department"], "department_name": meta["department_name"],
                    "semester": meta["semester"], "section": section["section"], "division": section["division"],
                    "weekday": DAYS[day], "weekday_name": DAY_NAMES[DAYS[day]],
                    "periods": f"{first}-{last}" if last != first else first,
                    "start": hhmm(start), "end": hhmm(end), "start_min": start, "end_min": end,
                    "subject": subject, "kind": kind, "room": room,
                    "rooms": [r.strip() for r in room.split("/")],
                    "academic_year": meta["academic_year"], "effective_from": section["effective_from"],
                    "version": section["version"], "source": meta["source"], "source_page": section["page"],
                    "status": meta["status"],
                })
    return rows


@lru_cache(maxsize=1)
def calendar():
    meta = sources()["calendars"][0]
    data = json.loads((DATA / meta["file"]).read_text(encoding="utf-8"))
    events = [{**e, "source": meta["source"], "academic_year": meta["academic_year"], "status": meta["status"],
               "calendar": meta["title"]} for e in data["events"]]
    return {"term": data["term"], "events": events, "meta": meta}


def events_on(day: date):
    iso = day.isoformat()
    return [e for e in calendar()["events"] if e["start"] <= iso <= e["end"]]


@lru_cache(maxsize=512)
def day_context(day: date):
    """Calendar facts for one date, used as forecasting and occupancy inputs."""
    term = calendar()["term"]
    iso = day.isoformat()
    events = events_on(day)
    in_term = term["start"] <= iso <= term["last_working_day"]
    holiday = next((e["title"] for e in events if e["kind"] == "holiday"), None)
    assessment = next((e["title"] for e in events if e["kind"] == "assessment"), None)
    covered = "2026-08-17" <= iso <= term["last_working_day"]
    instructional = in_term and day.weekday() < 6 and not holiday
    return {"date": iso, "covered": covered, "in_term": in_term, "holiday": holiday, "assessment": assessment,
            "instructional": instructional, "events": [e["title"] for e in events]}


def classes_in_room(room_code, day: date):
    ctx = day_context(day)
    if not ctx["instructional"]:
        return []
    iso = day.isoformat()
    return [r for r in timetable() if room_code in r["rooms"] and r["weekday"] == day.weekday()
            and r["effective_from"] <= iso and r["kind"] != "activity"]


def filter_timetable(department=None, semester=None, section=None, room=None, weekday=None, on=None, q=None):
    rows = timetable()
    if on:
        day = date.fromisoformat(on)
        if not day_context(day)["instructional"]:
            return []
        weekday = day.weekday()
        rows = [r for r in rows if r["effective_from"] <= day.isoformat()]
    if department:
        rows = [r for r in rows if r["department"] == department]
    if semester:
        rows = [r for r in rows if r["semester"] == int(semester)]
    if section:
        rows = [r for r in rows if r["section"] == section]
    if room:
        rows = [r for r in rows if r["kind"] != "activity"
                and any(room.strip().casefold() == x.casefold() for x in r["rooms"])]
    if weekday is not None and weekday != "":
        rows = [r for r in rows if r["weekday"] == int(weekday)]
    if q:
        def normalize(text):
            return re.sub(r"[\s-]+", "", text.casefold())

        def matches(row):
            section_id = f"{row['semester']}{row['section']}"
            fields = [row["subject"], row["section"], row["department"], row["department_name"],
                      section_id, row["department"] + section_id]
            if row["kind"] != "activity":
                fields.extend(row["rooms"])
            return any(query in normalize(value) for value in fields)

        query = normalize(q)
        if query:
            rows = [r for r in rows if matches(r)]
    return rows


def month_view(year, month):
    first = date(year, month, 1)
    last = (first.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)
    days = []
    d = first
    while d <= last:
        days.append(day_context(d))
        d += timedelta(days=1)
    covered = any(x["covered"] for x in days)
    return {"year": year, "month": month, "days": days, "verified": covered,
            "message": None if covered else "No verified published calendar information is imported for this month."}
