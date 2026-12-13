"""Local, non-serving weather experiment. Never obtain retrospectively observed weather."""
from bisect import bisect_right
from datetime import datetime, timedelta, timezone
import hashlib
import json
import math

from . import account_model, accounts, live
from .account_model import STEP, HORIZON

UTC = timezone.utc
DAY = timedelta(days=1)
MAX_AGE = timedelta(hours=2)
VERSION = "hourly-celsius-v1"
DDL = """CREATE TABLE IF NOT EXISTS forecast_archive (
    location_digest TEXT, retrieved TEXT, provider TEXT, unit TEXT, quality TEXT, hours TEXT,
    PRIMARY KEY(location_digest,retrieved))"""


def capture(db, location, retrieved, hourly):
    """Store public hourly forecast values separately from current observations."""
    values = {}
    for timestamp, value in zip(hourly["time"], hourly["temperature_2m"]):
        try:
            hour = datetime.fromtimestamp(timestamp, UTC)
            celsius = float(value)
        except (TypeError, ValueError, OverflowError, OSError):
            continue
        if (math.isfinite(celsius) and not (hour.minute or hour.second or hour.microsecond)
                and retrieved - timedelta(hours=1) < hour <= retrieved + DAY):
            values[hour.isoformat()] = celsius
    if not values:
        return
    db.execute(DDL)
    db.execute("INSERT OR IGNORE INTO forecast_archive VALUES(?,?,?,?,?,?)",
               (live.digest(location), retrieved.astimezone(UTC).isoformat(), "Open-Meteo", "C",
                "complete" if len(values) == 25 else "partial", json.dumps(values, sort_keys=True)))
    db.execute("DELETE FROM forecast_archive WHERE retrieved<?", ((retrieved.astimezone(UTC) - 90 * DAY).isoformat(),))


def archive(db, location):
    if not location or not db.execute("SELECT 1 FROM sqlite_master WHERE name='forecast_archive'").fetchone():
        return []
    return [(datetime.fromisoformat(row[0]), json.loads(row[1])) for row in db.execute(
        """SELECT retrieved,hours FROM forecast_archive WHERE location_digest=? AND provider='Open-Meteo'
           AND unit='C' ORDER BY retrieved""", (live.digest(location),))]


def features(history, issued, stamps):
    # Training uses the most recent forecast available at a fixed 24-hour lead.
    # All future targets use one common issue, never a later provider refresh.
    times = [t for t, _ in history]
    values = {}
    for t in stamps:
        cutoff = issued if t > issued else t - DAY
        idx = bisect_right(times, cutoff) - 1
        if idx < 0 or cutoff - times[idx] > MAX_AGE:
            continue
        hour = (t - STEP).astimezone(UTC).replace(minute=0, second=0, microsecond=0)
        temp = history[idx][1].get(hour.isoformat())
        if temp is not None and math.isfinite(temp):
            values[t] = temp
    fingerprint = [VERSION, account_model.PARAMS, account_model.ROUNDS,
                   [(t.isoformat(), v) for t, v in sorted(values.items())]]
    return {"digest": hashlib.sha256(json.dumps(fingerprint, sort_keys=True).encode()).hexdigest(), "values": values}


def compare(key, tables, room, zone, history, issue=None):
    valid = {datetime.fromisoformat(r["interval_end"]).astimezone(UTC): r for r in tables["readings"]
             if r["room"] == room and r.get("kw") not in (None, "")}
    if not valid:
        return dict(reason="No room readings", baseline=None, candidate=None)
    issued = issue or max(valid)
    known = {t: r for t, r in valid.items() if t <= issued}
    inputs = (key, tables, list(known.values()), zone, accounts.in_class, accounts.closed_day)
    result = dict(issued=issued.isoformat(), baseline=None, candidate=None, experimental=True)
    if not known or max(known) != issued:
        return dict(result, reason="Room does not reach issue time")
    base = account_model.forecast(*inputs)
    if not base:
        return dict(result, reason="Insufficient consecutive history. Keep the existing weekly fallback.")
    result["baseline"] = base["rooms"][room]["points"]
    targets = [issued + STEP * i for i in range(1, HORIZON + 1)]
    experiment = features(history, issued, list(known) + targets)
    if not all(t in experiment["values"] for t in targets):
        return dict(result, reason="Missing, stale or incomplete forecast at issue time")
    if sum(t in experiment["values"] for t in known) < account_model.MIN_ROWS:
        return dict(result, reason="Fewer than 192 historical forecast matches")
    try:
        candidate = account_model.forecast(*inputs, experiment=experiment)
    except (RuntimeError, ImportError, OSError, ValueError):
        return dict(result, reason="Experimental model unavailable")
    return dict(result, candidate=candidate["rooms"][room]["points"], version=VERSION,
                digest=experiment["digest"], reason="Experimental only")


def metrics(actual, forecast):
    errors = [x - y for x, y in zip(forecast, actual, strict=True)]
    return {"mae_kw": math.fsum(map(abs, errors)) / len(errors),
            "bias_kw": math.fsum(errors) / len(errors),
            "energy_error_kwh": abs(math.fsum(errors)) / 4,
            "peak_error_kw": abs(max(forecast) - max(actual))}


def evaluation(tables, room, zone, history, issues):
    """Evaluate fixed, non-overlapping daily origins. Never promote a production model."""
    if not issues or any(b - a != DAY for a, b in zip(issues, issues[1:])):
        raise ValueError("Choose consecutive UTC forecast days.")
    series = {datetime.fromisoformat(r["interval_end"]): float(r["kw"]) for r in tables["readings"]
              if r["room"] == room and r.get("kw") not in (None, "")}
    rows = []
    for issue in issues:
        result = compare(("offline", VERSION), tables, room, zone, history, issue)
        stamps = [issue + STEP * i for i in range(1, HORIZON + 1)]
        row = dict(issued=issue.isoformat(), reason=result["reason"])
        if all(t in series for t in stamps):
            actual = [series[t] for t in stamps]
            for label, lag in [("daily", DAY), ("weekly", 7 * DAY)]:
                if all(t - lag in series for t in stamps):
                    row[label] = metrics(actual, [series[t - lag] for t in stamps])
            for label in ("baseline", "candidate"):
                if result[label]:
                    row[label] = metrics(actual, [p["model"] for p in result[label]])
        rows.append(row)
    final = rows[-28:]
    paired = [r for r in final if "candidate" in r and "baseline" in r]
    scores = {key: {measure: math.fsum(r[key][measure] for r in paired) / len(paired)
                    for measure in paired[0][key]} for key in ("baseline", "candidate")} if paired else {}
    eligible = False
    if len(paired) == 28:
        a, b = scores["baseline"], scores["candidate"]
        eligible = (a["mae_kw"] > 0 and b["mae_kw"] <= .97 * a["mae_kw"]
                    and b["peak_error_kw"] <= 1.02 * a["peak_error_kw"])
    return dict(room=room, days=rows, paired_final_days=len(paired), scores=scores, meets_threshold=eligible,
                final_coverage={k: sum(k in r for r in final) for k in ("baseline", "candidate", "daily", "weekly")})
