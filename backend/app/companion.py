"""Separate local report and calendar pages. No changes to the SPA or its polling endpoints."""
from datetime import date, datetime, timedelta
from html import escape
from hashlib import sha256
import os
import json
from pathlib import Path
import subprocess
import time
from typing import Literal
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

from . import accounts, auth, college, demo_sessions, forecast_jobs, impact, impact_questions, impact_views, live, memberships, prospective, rates, report_store, weather_model
from . import field_validation
from .storage import transaction


def local_only():
    if os.getenv("WATTWISE_HOSTED") == "1":
        raise HTTPException(404, "Local companion only.")


router = APIRouter(dependencies=[Depends(local_only)])
router.include_router(memberships.router)


class TrialRoom(BaseModel):
    room: str = Field(min_length=1, max_length=80)


@router.post("/api/impact/trials", status_code=201)
def enroll_trial(body: TrialRoom, owner=Depends(accounts.confirmed)):
    return prospective.enroll(owner, body.room)


@router.get("/api/impact/trials")
def trials(owner=Depends(accounts.analyst)):
    with transaction() as db:
        return [dict(row) for row in db.execute("""SELECT id,room,enrolled FROM room_trials
                                                  WHERE owner=? ORDER BY enrolled DESC""", (owner,))]


@router.delete("/api/impact/trials/{trial}")
def stop_trial(trial: str, owner=Depends(accounts.confirmed)):
    return prospective.stop(owner, trial)


@router.get("/api/impact/trials/readiness")
def trial_readiness(room: str = Query(min_length=1, max_length=80), owner=Depends(accounts.analyst)):
    return field_validation.readiness(owner, room)


@router.get("/api/impact/trials/{trial}")
def trial_review(trial: str, owner=Depends(accounts.analyst)):
    return prospective.review(owner, trial)


def frozen(session, snapshot=None, start=None, end=None, forecast=False):
    report_store.ready()
    token, owner = session["token"], session["campus_id"]
    admin = session["role"] == auth.ADMIN_ROLE
    if not admin and session["role"] != auth.ANALYST_ROLE:
        raise HTTPException(403, "An active campus session is required.")
    reuse = None
    with transaction() as db:
        run = demo_sessions.current(db, session) if admin else None
        scope = run["id"] if admin else ""
        if snapshot:
            return report_store.fetch(db, token, scope, time.time(), snapshot=snapshot)
        if admin:
            result = impact.demo_snapshot(db, run, start, end)
        else:
            generation = report_store.version(db, owner)
            key = (impact.METHOD, start, end, forecast, int(live.now().timestamp()) // 30, generation)
            reuse = sha256(repr(key).encode()).hexdigest()
            cached = report_store.fetch(db, token, scope, time.time(), reuse=reuse)
            if cached is not None:
                return cached
    if not admin:
        result = impact.analyst_snapshot(owner, start, end, forecast=forecast)
        # Concurrent writes advance the generation in the same transaction.
        # Don't associate a changed report with a previously observed generation.
        with transaction() as db:
            if generation != report_store.version(db, owner):
                reuse = None
    impact.identify(result)
    report_store.save(token, scope, result, reuse)
    return result


@router.get("/api/impact/companion.js")
def script(session=Depends(auth.require_account)):
    return Response(Path(__file__).with_name("companion.js").read_bytes(), media_type="text/javascript")


@router.get("/api/impact")
def report(start: date | None = None, end: date | None = None, forecast: bool = False,
           snapshot: str | None = Query(None, pattern="^[a-f0-9]{24}$"),
           format: Literal["html", "json", "summary", "csv", "pdf"] = "html", session=Depends(auth.require_account)):
    if snapshot and (start or end or forecast):
        raise HTTPException(422, "Use a frozen snapshot or a new selection.")
    r = frozen(session, snapshot, start, end, forecast)
    if format == "summary":
        return summary(r)
    if format == "json":
        return r
    if format == "html":
        return HTMLResponse(impact_views.dashboard(r, "/api/impact"))
    try:
        data = impact_views.pdf_bytes(r) if format == "pdf" else impact_views.csv_bytes(r)
    except (RuntimeError, OSError, subprocess.SubprocessError) as exc:
        raise HTTPException(503, "PDF unavailable. Check local report dependencies or use CSV.") from exc
    return Response(data, media_type="application/pdf" if format == "pdf" else "text/csv",
                    headers={"Content-Disposition": f'attachment; filename="impact-{r["snapshot"]}.{format}"'})


def _sections(report):
    return dict(rooms=report["rooms"], decisions=report["decisions"],
                contributors=(report.get("peak") or {}).get("contributors", []),
                forecast_contributors=report.get("forecast", {}).get("peak", {}).get("contributors", []))


def summary(report):
    parts = _sections(report)
    result = {k: v for k, v in report.items() if k not in ("rooms", "decisions")}
    result["counts"] = {k: len(v) for k, v in parts.items()}
    if result.get("peak"):
        result["peak"] = {k: v for k, v in report["peak"].items() if k != "contributors"}
    if result.get("forecast"):
        prediction = report["forecast"]
        result["forecast"] = {**prediction, "peak": {k: v for k, v in prediction["peak"].items()
                                                     if k != "contributors"}}
    return result


@router.get("/api/impact/details")
def details(section: Literal["rooms", "decisions", "contributors", "forecast_contributors"],
            snapshot: str = Query(pattern="^[a-f0-9]{24}$"),
            offset: int = Query(0, ge=0), limit: int = Query(25, ge=1, le=100),
            session=Depends(auth.require_account)):
    rows = _sections(frozen(session, snapshot))[section]
    return dict(snapshot=snapshot, section=section, total=len(rows), offset=offset,
                next_offset=offset + limit if offset + limit < len(rows) else None,
                items=rows[offset:offset + limit])


@router.post("/api/impact/forecast-jobs", status_code=202)
def queue_peak(owner=Depends(accounts.analyst)):
    return forecast_jobs.submit(owner)


@router.get("/api/impact/forecast-jobs/{job}")
def peak_status(job: str, owner=Depends(accounts.analyst)):
    return forecast_jobs.lookup(owner, job)


@router.get("/api/impact/rates")
def rate_history(owner=Depends(accounts.analyst)):
    with transaction() as db:
        row = db.execute("SELECT revision, setup FROM analyst_accounts WHERE campus_id=?", (owner,)).fetchone()
        if not row:
            raise HTTPException(404, "Campus no longer available.")
        periods = rates.read(db, owner) or [rates.current(json.loads(row["setup"]))]
        return dict(revision=row["revision"], periods=periods)


@router.put("/api/impact/rates")
def historical_rates(body: rates.Schedule, owner=Depends(accounts.confirmed)):
    with transaction(True) as db:
        return rates.replace(db, owner, body, live.now())


@router.get("/api/impact/weather-trial")
def weather_trial(room: str = Query(min_length=1, max_length=80), owner=Depends(accounts.analyst)):
    with transaction() as db:
        setup, revision, tables, _, _, latest = accounts._campus_data(db, owner)
        if not any(x["room"] == room for x in tables["rooms"]):
            raise HTTPException(404, "Choose a room in this account.")
        history = weather_model.archive(db, live.location(setup))
    issued = max((datetime.fromisoformat(r["interval_end"]) for r in latest.values()), default=None)
    return weather_model.compare((owner, revision), tables, room, accounts.campus_zone(setup["timezone"]), history, issued)


class Question(BaseModel):
    snapshot: str = Field(pattern="^[a-f0-9]{24}$")
    question: str = Field(min_length=1, max_length=180)


@router.post("/api/impact/ask")
def ask(body: Question, session=Depends(auth.require_account)):
    return impact_questions.answer(frozen(session, body.snapshot), body.question)


@router.get("/api/impact/calendar")
def agenda(on: date | None = None, view: Literal["month", "year"] = "month",
           room: str = Query("", max_length=80), admin=auth.Admin):
    if not on:
        with transaction() as db:
            on = datetime.fromisoformat(demo_sessions.current(db, admin)["clock"]).date()
    if not 1901 <= on.year <= 2099:
        raise HTTPException(422, "Choose a date in 1901 to 2099.")
    ctx = college.day_context(on)
    classes = [x for x in college.filter_timetable(on=on.isoformat(), room=room) if x["kind"] != "activity"]
    def link(day, label, mode=view):
        params = urlencode(dict(on=day.isoformat(), view=mode, room=room))
        selected = ' aria-current="date"' if day == on and mode == view else ""
        anchor = "resume" if mode != view else "selected"
        return f'<a{selected} href="?{escape(params)}#{anchor}">{escape(label)}</a>'
    status = ("Uncovered date" if not ctx["covered"] else "Holiday" if ctx["holiday"] else
              "Instructional day" if ctx["instructional"] else "No scheduled teaching")
    count = f'{len(classes)} classes' if ctx["covered"] else "Class count unavailable"
    parts = [f"""<script defer src="/api/impact/companion.js"></script><nav><a href="/">Console</a><a href="/api/impact">Simulation report</a>
{link(on, "Month", "month")}{link(on, "Year", "year")}</nav>
<form><label>Selected date<input type="date" name="on" value="{on}" min="1901-01-01" max="2099-12-31"></label>
<label>Room filter<input name="room" value="{escape(room)}" maxlength="80"></label>
<input type="hidden" name="view" value="{view}"><button>Show day</button></form>
<section class="note" id="selected" tabindex="-1"><h2>{on.strftime('%A, %d %B %Y')}</h2>
<strong>{status} · {count}</strong><ul>"""]
    parts.extend(f'<li>{escape(title)}</li>' for title in ctx["events"])
    parts.append("</ul><nav>")
    if on > date(1901, 1, 1):
        parts.append(link(on - timedelta(days=1), "Previous day"))
    if on < date(2099, 12, 31):
        parts.append(link(on + timedelta(days=1), "Next day"))
    parts.append("</nav></section>")
    months = [on.month] if view == "month" else range(1, 13)
    for month in months:
        d = date(on.year, month, 1)
        parts.append(f'<section><h2>{d.strftime("%B %Y")}</h2><nav>')
        for item in college.month_view(on.year, month)["days"]:
            day = date.fromisoformat(item["date"])
            label = day.strftime("%a %d") + (" *" if item["events"] else "")
            parts.append(link(day, label))
        parts.append("</nav></section>")
    style = '<style>nav a{min-height:44px;padding:10px 9px;background:#e6f0f3;border-radius:5px}a[aria-current]{background:#106858;color:white}</style>'
    return HTMLResponse(impact_views.page("Academic calendar", "DEMO", "BMSIT&M · * indicates events", style + "".join(parts)))
