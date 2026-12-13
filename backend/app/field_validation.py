"""Read-only evidence check for settled campus days. Never recreates past forecasts."""
from datetime import datetime, time, timedelta, timezone
import json
import math

from fastapi import HTTPException

from . import accounts, live, prospective, weather_model
from .account_model import HORIZON, MIN_ROWS, STEP
from .storage import transaction

DAY = timedelta(days=1)
UTC = timezone.utc


def bounds(now, zone):
    if now.tzinfo is None:
        raise ValueError("A timezone-aware check time is required.")
    # The day ending at local midnight is settled one hour later.
    stop = (now.astimezone(UTC) - prospective.GRACE).astimezone(zone).date()
    first = stop - prospective.DAYS * DAY
    return [datetime.combine(first + d * DAY, time.min, zone).astimezone(UTC)
            for d in range(prospective.DAYS+1)]


def evaluate(boundaries, samples, archive):
    """Measure device completeness and archived input coverage, not model accuracy."""
    if len(boundaries) != prospective.DAYS+1:
        raise ValueError("Expected 28 complete local dates.")
    receipts = {}
    for stamp, kw, received in samples:
        if (not received or not isinstance(kw, (int, float)) or not math.isfinite(kw) or kw < 0):
            continue
        try:
            end, arrived = datetime.fromisoformat(stamp), datetime.fromisoformat(received)
        except (TypeError, ValueError):
            continue
        if end.tzinfo is None or arrived.tzinfo is None or arrived < end:
            continue
        if end in receipts:
            raise ValueError("Duplicate meter interval.")
        receipts[end.astimezone(UTC)] = arrived.astimezone(UTC)

    days = []
    for issue, stop in zip(boundaries, boundaries[1:]):
        regular = stop-issue == DAY and issue.minute % 15 == 0
        if not regular:
            days.append(dict(issue=issue.isoformat(), ready=False, reason="nonstandard_day"))
            continue
        targets = [issue + j*STEP for j in range(1, HORIZON+1)]
        cutoff = stop + prospective.GRACE
        missing = [t for t in targets if t not in receipts]
        late = [t for t in targets if t in receipts and receipts[t] > cutoff]
        # Only inputs which could have arrived before the issue window closed.
        history = [t for t, arrived in receipts.items() if issue-28*DAY < t <= issue and arrived < issue+STEP]
        known = set(history)
        train = sum(issue-j*STEP in known for j in range(MIN_ROWS))
        weekly = sum(t-7*DAY in known for t in targets)
        values = weather_model.features(archive, issue, history+targets)["values"]
        matches = sum(t in values for t in history)
        gaps = [t for t in targets if t not in values]
        meter_ok = not (missing or late)
        inputs_ok = train == MIN_ROWS and weekly == HORIZON
        weather_ok = not gaps and matches >= MIN_ROWS
        days.append(dict(issue=issue.isoformat(), ready=meter_ok and inputs_ok and weather_ok,
                         meter_complete=meter_ok, history_complete=inputs_ok, weather_complete=weather_ok,
                         missing=[t.isoformat() for t in missing], late=[t.isoformat() for t in late],
                         missing_weather=[t.isoformat() for t in gaps],
                         history_slots=train, weekly_slots=weekly, historical_weather_matches=matches))
    count = sum(d["ready"] for d in days)
    return dict(days=days, paired_input_days=count, required_days=prospective.DAYS,
                meter_days=sum(bool(d.get("meter_complete")) for d in days),
                weather_days=sum(bool(d.get("weather_complete")) for d in days),
                inputs_ready=count == prospective.DAYS, evidence="historical_input_coverage",
                forecast_validated=False, auto_promote=False)


def check(db, owner, room, now):
    row = db.execute("SELECT setup FROM analyst_accounts WHERE campus_id=?", (owner,)).fetchone()
    if not row:
        raise HTTPException(404, "Campus unavailable.")
    setup = json.loads(row[0])
    if room not in live.rooms(setup):
        raise HTTPException(404, "Room unavailable.")
    boundaries = bounds(now, accounts.campus_zone(setup["timezone"]))
    samples = db.execute("""SELECT stamp,kw,kw_received FROM campus_samples
                            WHERE owner=? AND room=? AND stamp>? AND stamp<=? ORDER BY stamp""",
                         (owner, room, (boundaries[0]-28*DAY).isoformat(), boundaries[-1].isoformat()))
    location = live.location(setup)
    archive = weather_model.archive(db, location)
    return dict(evaluate(boundaries, samples, archive), location_configured=bool(location),
                archived_issues=len(archive))


def readiness(owner, room):
    with transaction() as db:
        return check(db, owner, room, live.now())
