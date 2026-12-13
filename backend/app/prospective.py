"""Opt-in, fixed 28-day room trials. Forecasts are frozen before the first target ends."""
import asyncio
from datetime import datetime, time, timedelta, timezone
import json
import logging
import math
import secrets
from statistics import mean

from fastapi import HTTPException

from . import accounts, live, peak_trial, weather_model
from .account_model import STEP, HORIZON
from .storage import transaction

UTC = timezone.utc
DAY = timedelta(days=1)
GRACE = timedelta(hours=1)
DAYS = 28
PROTOCOL = "room-midnight-v1"
RULES = dict(days=DAYS, horizon=HORIZON, peak_time_ratio=.70, peak_kw_ratio=.90,
             weather_mae_ratio=.97, weather_peak_ratio=1.02, settlement_minutes=60,
             weekly_lag_days=7, weather_version=weather_model.VERSION, version=PROTOCOL)


def initialize(db):
    db.execute("""CREATE TABLE IF NOT EXISTS room_trials (
        id TEXT PRIMARY KEY, owner TEXT NOT NULL, room TEXT NOT NULL, revision INTEGER NOT NULL,
        enrolled TEXT NOT NULL, rules TEXT NOT NULL)""")
    db.execute("CREATE INDEX IF NOT EXISTS trial_owner ON room_trials(owner,enrolled)")
    db.execute("""CREATE TABLE IF NOT EXISTS trial_days (
        trial TEXT NOT NULL, issue TEXT NOT NULL, state TEXT NOT NULL, due TEXT,
        captured TEXT, predictions TEXT, actual TEXT, reason TEXT, PRIMARY KEY(trial,issue))""")
    db.execute("CREATE INDEX IF NOT EXISTS trial_due ON trial_days(due) WHERE due IS NOT NULL")
    db.execute("""CREATE TRIGGER IF NOT EXISTS stop_changed_trials AFTER UPDATE OF revision ON analyst_accounts
        WHEN OLD.revision<>NEW.revision BEGIN
        UPDATE trial_days SET state='excluded',due=NULL,reason='setup_changed'
        WHERE trial IN (SELECT id FROM room_trials WHERE owner=NEW.campus_id) AND due IS NOT NULL;
    END""")
    db.execute("""CREATE TRIGGER IF NOT EXISTS clear_trials AFTER DELETE ON analyst_accounts BEGIN
        DELETE FROM trial_days WHERE trial IN (SELECT id FROM room_trials WHERE owner=OLD.campus_id);
        DELETE FROM room_trials WHERE owner=OLD.campus_id;
    END""")


def enroll(owner, room):
    with transaction(True) as db:
        setup, revision, tables, *_ = accounts._campus_data(db, owner)
        if not any(r["room"] == room for r in tables["rooms"]):
            raise HTTPException(404, "Choose a room from this campus.")
        if db.execute("""SELECT 1 FROM room_trials t JOIN trial_days d ON d.trial=t.id
                         WHERE t.owner=? AND t.room=? AND d.due IS NOT NULL""", (owner, room)).fetchone():
            raise HTTPException(409, "A trial is already active for this room.")
        now = live.now().astimezone(UTC)
        zone = accounts.campus_zone(setup["timezone"])
        first = now.astimezone(zone).date() + DAY
        trial = secrets.token_hex(16)
        db.execute("INSERT INTO room_trials VALUES(?,?,?,?,?,?)",
                   (trial, owner, room, revision, now.isoformat(), json.dumps(RULES)))
        for i in range(DAYS):
            day = first + i * DAY
            issue = datetime.combine(day, time.min, zone).astimezone(UTC)
            stop = datetime.combine(day + DAY, time.min, zone).astimezone(UTC)
            regular = stop - issue == DAY and issue.minute % 15 == 0
            db.execute("INSERT INTO trial_days(trial,issue,state,due,reason) VALUES(?,?,?,?,?)",
                       (trial, issue.isoformat(), "pending" if regular else "excluded",
                        issue.isoformat() if regular else None, None if regular else "nonstandard_day"))
    return dict(id=trial, room=room, first_day=str(first), rules=RULES)


def stop(owner, trial):
    # Preserve scored days and previously issued curves for review.
    with transaction(True) as db:
        changed = db.execute("""UPDATE trial_days SET state='excluded',reason='stopped',due=NULL
                                WHERE due IS NOT NULL AND trial=? AND trial IN
                                (SELECT id FROM room_trials WHERE owner=?)""", (trial, owner)).rowcount
        if not changed:
            raise HTTPException(404, "Active trial unavailable.")
    return dict(stopped=changed)


def _predict(row, issue):
    with transaction() as db:
        setup, revision, tables, *_ = accounts._campus_data(db, row["owner"])
        archive = weather_model.archive(db, live.location(setup))
    if revision != row["revision"]:
        return None, "setup_changed"
    zone = accounts.campus_zone(setup["timezone"])
    history = {datetime.fromisoformat(r["interval_end"]).astimezone(UTC): float(r["kw"])
               for r in tables["readings"] if r["room"] == row["room"] and r.get("kw") not in ("", None)
               and datetime.fromisoformat(r["interval_end"]) <= issue}
    if issue not in history:
        return None, "awaiting_midnight_reading"
    result = weather_model.compare((row["owner"], revision), tables, row["room"], zone, archive, issue)
    if not result["baseline"]:
        return None, "insufficient_history"
    current = [p["model"] for p in result["baseline"]]
    weekly = [p["baseline"] for p in result["baseline"]]
    if None in weekly:
        return None, "missing_weekly_slots"
    peaks, count = peak_trial.candidates(history, issue, zone, current)
    weather = [p["model"] for p in result["candidate"]] if result["candidate"] else None
    return dict(issued=current, weekly=weekly, median=peaks.get("median"), comparable_days=count,
                weather=weather, weather_digest=result.get("digest"), weather_reason=result["reason"]), None


def _observations(db, row, issue):
    # Only actual device readings received by the fixed settlement cutoff are eligible.
    end = issue + DAY
    raw = db.execute("""SELECT stamp,kw,kw_received FROM campus_samples
                        WHERE owner=? AND room=? AND stamp>? AND stamp<=? AND kw IS NOT NULL""",
                     (row["owner"], row["room"], issue.isoformat(), end.isoformat()))
    values = {datetime.fromisoformat(t): kw for t, kw, received in raw if received
              and datetime.fromisoformat(t) <= datetime.fromisoformat(received) <= end + GRACE
              and math.isfinite(kw) and kw >= 0}
    return [values.get(issue + STEP * i) for i in range(1, HORIZON+1)]


def run_one():
    """Multiple local workers may compute. Only the first state transition can commit."""
    now = live.now().astimezone(UTC)
    with transaction() as db:
        row = db.execute("""SELECT d.*,t.owner,t.room,t.revision,t.rules FROM trial_days d
                            JOIN room_trials t ON d.trial=t.id WHERE due<=?
                            ORDER BY due LIMIT 1""", (now.isoformat(),)).fetchone()
    if not row:
        return False
    issue = datetime.fromisoformat(row["issue"])
    prediction = reason = None
    if json.loads(row["rules"]) != RULES:
        reason = "protocol_changed"
    elif row["state"] == "pending":
        if now >= issue + STEP:
            reason = row["reason"] or "missed_issue"
        else:
            try:
                prediction, reason = _predict(row, issue)
            except Exception:
                logging.getLogger(__name__).exception("Room trial computation unavailable")
                reason = "model_unavailable"

    with transaction(True) as db:
        now = live.now().astimezone(UTC)
        current = db.execute("SELECT revision FROM analyst_accounts WHERE campus_id=?", (row["owner"],)).fetchone()
        if not current or current[0] != row["revision"]:
            reason = "setup_changed"
        state, due, actual, captured = "excluded", None, None, None
        if row["state"] == "issued" and not reason:
            values = _observations(db, row, issue)
            actual = json.dumps(values)
            if None in values:
                reason = "incomplete_device_outcome"
            else:
                state = "scored"
        elif row["state"] == "pending" and issue <= now < issue + STEP:
            if prediction and not reason:
                state, due, captured = "issued", (issue + DAY + GRACE).isoformat(), now.isoformat()
            elif reason in ("awaiting_midnight_reading", "model_unavailable", "insufficient_history", "missing_weekly_slots"):
                state, due = "pending", min(now + timedelta(seconds=30), issue + STEP).isoformat()
        elif prediction:
            reason = "missed_issue"
        db.execute("""UPDATE trial_days SET state=?,due=?,captured=coalesce(captured,?),
                      predictions=coalesce(predictions,?),actual=?,reason=?
                      WHERE trial=? AND issue=? AND state=? AND due=?""",
                   (state, due, captured, json.dumps(prediction, allow_nan=False) if state == "issued" else None,
                    actual, reason, row["trial"], row["issue"], row["state"], row["due"]))
    return True


def scores(pairs, rules):
    peaks, weather = [], []
    for prediction, actual in pairs:
        if prediction["median"] is not None:
            truth = peak_trial.first_peak(actual)
            row = {}
            for key in ("issued", "weekly", "median"):
                curve = prediction[key]
                idx, kw = curve if key == "median" else (peak_trial.first_peak(curve), max(curve))
                row[key] = (abs(idx-truth)*15, abs(kw-max(actual)))
            peaks.append(row)
        if prediction["weather"] is not None:
            weather.append({k: weather_model.metrics(actual, prediction[k]) for k in ("issued", "weekly", "weather")})

    p = {k: dict(minutes=mean(row[k][0] for row in peaks), kw=mean(row[k][1] for row in peaks),
                 within_15=sum(row[k][0] <= 15 for row in peaks)) for k in peaks[0]} if peaks else {}
    w = {k: {m: mean(row[k][m] for row in weather) for m in weather[0][k]} for k in weather[0]} if weather else {}
    peak_pass = (len(peaks) == rules["days"] and p["issued"]["minutes"] > 0 and p["issued"]["kw"] > 0
                 and p["median"]["minutes"] <= rules["peak_time_ratio"] * p["issued"]["minutes"]
                 and p["median"]["kw"] <= rules["peak_kw_ratio"] * p["issued"]["kw"]
                 and p["median"]["within_15"] > max(p[k]["within_15"] for k in ("issued", "weekly")))
    weather_pass = (len(weather) == rules["days"] and w["issued"]["mae_kw"] > 0
                    and w["weather"]["mae_kw"] <= rules["weather_mae_ratio"] * w["issued"]["mae_kw"]
                    and w["weather"]["peak_error_kw"] <= rules["weather_peak_ratio"] * w["issued"]["peak_error_kw"])
    return dict(peak_days=len(peaks), weather_days=len(weather), peak=p, weather=w,
                peak_eligible=peak_pass, weather_eligible=weather_pass, auto_promote=False)


def review(owner, trial):
    with transaction() as db:
        info = db.execute("SELECT room,enrolled,rules FROM room_trials WHERE owner=? AND id=?", (owner, trial)).fetchone()
        if not info:
            raise HTTPException(404, "Trial unavailable.")
        rows = db.execute("SELECT * FROM trial_days WHERE trial=? ORDER BY issue", (trial,)).fetchall()
    days, pairs = [], []
    for row in rows:
        prediction = json.loads(row["predictions"]) if row["predictions"] else None
        actual = json.loads(row["actual"]) if row["actual"] else None
        days.append(dict(issue=row["issue"], captured=row["captured"], state=row["state"],
                         reason=row["reason"], predictions=prediction, actual=actual))
        if row["state"] == "scored":
            pairs.append((prediction, actual))
    rules = json.loads(info["rules"])
    return dict(id=trial, room=info["room"], enrolled=info["enrolled"], rules=rules, days=days,
                results=scores(pairs, rules))


async def worker(stop):
    while not stop.is_set():
        try:
            if await asyncio.to_thread(run_one):
                continue
        except Exception:
            logging.getLogger(__name__).exception("Trial worker will retry")
        try:
            await asyncio.wait_for(stop.wait(), timeout=15)
        except TimeoutError:
            pass
