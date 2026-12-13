"""Rolling evaluation of WattWise's analyst model on the public UNICON sample.

Run from the repository root with python -m scripts.evaluate_unicon.
Network access is opt-in. No application database is needed.
"""
import argparse
import csv
import hashlib
import io
import json
import math
import platform
from collections import Counter
from datetime import date, datetime, time, timedelta, timezone
from importlib.metadata import version
from pathlib import Path
from zoneinfo import ZoneInfo

import lightgbm as lgb
import numpy as np

from backend.app import account_model as model
from backend.app.accounts import closed_day, in_class

ROOT = Path(__file__).resolve().parents[1]
REVISION = "40173d78826738e54c20fed52529a1dce3bab3f3"
DATA_URL = f"https://raw.githubusercontent.com/CDAC-lab/UNICON/{REVISION}/data/nmi_consumption_sub.csv"
SHA256 = "48ae0de4a1ac6cf726eb5fb10067e4bfccf29b12af459441cc6a39a50434a7f3"
SOURCE = ROOT / "runtime" / "phase2" / "nmi_consumption_sub.csv"
OUTPUT = ROOT / "docs" / "evaluation" / "unicon"
START = date(2019, 1, 29)
DAYS = 336
HISTORY = 28 * 96
STEP = timedelta(minutes=15)
DAY = timedelta(days=1)
UTC = timezone.utc
FIXED = timezone(timedelta(hours=10))
ROOM = "nmi5"
MODELS = ("audit", "current", "daily", "weekly")
BOOTSTRAPS = 10000
SEED = 20261213


def digest(data):
    return hashlib.sha256(data).hexdigest()


def source_bytes(path, download):
    if path.exists():
        raw = path.read_bytes()
    elif download:
        import httpx
        response = httpx.get(DATA_URL, timeout=40)
        response.raise_for_status()
        raw = response.content
    else:
        raise ValueError(f"Missing sample at {path}. Use --download once or supply the pinned file with --input.")
    if digest(raw) != SHA256:
        raise ValueError("Dataset checksum mismatch. No results written. Supply the original UNICON sample.")
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as stream:
            stream.write(raw)
    return raw


def clock_to_utc(local, zone):
    """Exclude ambiguous and nonexistent wall-clock stamps instead of resolving them by guesswork."""
    stamp = local.replace(tzinfo=zone).astimezone(UTC)
    if stamp.astimezone(zone).replace(tzinfo=None) != local:
        return None, "nonexistent_time"
    if local.replace(tzinfo=zone, fold=1).astimezone(UTC) != stamp:
        return None, "ambiguous_time"
    return stamp, None


def parse_sample(raw, zone):
    reader = csv.DictReader(io.StringIO(raw.decode("utf-8-sig")))
    if not {"meter_id", "timestamp", "demand_kW"}.issubset(reader.fieldnames or []):
        raise ValueError("Unexpected UNICON columns")
    values, duplicates, counts = {}, set(), Counter()
    for row in reader:
        counts["rows"] += 1
        if row["meter_id"] != "5":
            counts["other_meter"] += 1
            continue
        try:
            local = datetime.fromisoformat(row["timestamp"])
            kw = float(row["demand_kW"])
        except (ValueError, TypeError):
            counts["malformed"] += 1
            continue
        if not math.isfinite(kw) or kw < 0:
            counts["invalid_demand"] += 1
            continue
        if local.tzinfo or local.minute % 15 or local.second or local.microsecond:
            counts["invalid_timestamp"] += 1
            continue
        stamp, problem = clock_to_utc(local, zone)
        if problem:
            counts[problem] += 1
        elif stamp in duplicates or stamp in values:
            counts["duplicate_rows"] += 1 + int(stamp in values)
            values.pop(stamp, None)
            duplicates.add(stamp)
        else:
            values[stamp] = kw
    counts["accepted"] = len(values)
    return values, dict(counts)


def select_window(values, cutoff):
    """The training slice is independent of every value after cutoff."""
    history = {}
    for i in range(HISTORY):
        t = cutoff - i * STEP
        if t in values:
            history[t] = values[t]
    return history


def target_times(cutoff):
    return [cutoff + i * STEP for i in range(1, 97)]


def exclusion(history, cutoff, targets, values):
    if cutoff not in history:
        return "missing_issue"
    if len(history) < math.ceil(.9 * HISTORY):
        return "history_below_90pct"
    for lag, reason in [(0, "incomplete_target"), (1, "incomplete_daily"), (7, "incomplete_weekly")]:
        if any(t - lag * DAY not in values for t in targets):
            return reason
    return None


def audit_forecast(history, targets, zone):
    """Reconstruct the v2.9 prediction path, which allowed gaps in the latest two days.

    Freeze the original features and fit; the separate internal holdout fit was only
    diagnostic and never supplied the day-ahead model. The live eligibility check is
    never modified or bypassed in the application.
    """
    def features(stamp):
        start = (stamp - STEP).astimezone(zone)
        return (start.weekday(), start.hour * 60 + start.minute, 0., 0.,
                history.get(stamp - 7 * DAY, math.nan), history.get(stamp - DAY, math.nan))

    stamps = sorted(history)
    x = np.array([features(t) for t in stamps], dtype=float)
    y = np.array([history[t] for t in stamps])
    regressor = lgb.train(AUDIT_PARAMS, lgb.Dataset(x, label=y), num_boost_round=80)
    predictions = regressor.predict(np.array([features(t) for t in targets]), num_threads=1)
    return [round(max(float(value), 0), 3) for value in predictions]


AUDIT_PARAMS = {"objective": "regression", "verbosity": -1, "num_threads": 1, "seed": 7,
                "num_leaves": 15, "learning_rate": 0.1, "min_data_in_leaf": 8}


def current_forecast(history, targets, zone):
    readings = [{"room": ROOM, "interval_end": t.isoformat(), "kw": kw} for t, kw in history.items()]
    result = model.forecast(("unicon-offline", 1), {}, readings, zone, in_class, closed_day)
    if not result:
        return None
    points = result["rooms"][ROOM]["points"]
    if [datetime.fromisoformat(p["time"]) for p in points] != targets:
        raise ValueError("Forecast horizon does not match evaluation targets")
    return [p["model"] for p in points]


def score(actual, forecast):
    actual, forecast = np.asarray(actual, dtype=float), np.asarray(forecast, dtype=float)
    if actual.shape != (96,) or forecast.shape != (96,) or not np.isfinite([actual, forecast]).all():
        raise ValueError("Each comparison needs 96 finite pairs")
    error = forecast - actual
    # Both use the first maximum on a tie, matching the analyst peak response.
    peak_offset = abs(int(np.argmax(forecast)) - int(np.argmax(actual)))
    return {"mae_kw": float(np.abs(error).mean()), "rmse_kw": float(np.sqrt(np.mean(error ** 2))),
            "peak_ae_kw": float(abs(forecast.max() - actual.max())),
            "peak_time_ae_min": 15 * peak_offset, "peak_within_15min": int(peak_offset <= 1),
            "energy_ae_kwh": float(abs(error.sum()) * .25), "bias_kw": float(error.mean())}


def day_result(values, zone, day, compare_audit):
    cutoff = datetime.combine(day, time.min, zone).astimezone(UTC)
    row = {"zone": str(zone), "day": day.isoformat(), "issue_utc": cutoff.isoformat(),
           "audit_status": "not_run", "current_status": "not_run"}
    history = select_window(values, cutoff)
    row["history_slots"] = len(history)
    targets = target_times(cutoff)
    next_midnight = datetime.combine(day + DAY, time.min, zone).astimezone(UTC)
    problem = "clock_change_day" if next_midnight != targets[-1] else exclusion(history, cutoff, targets, values)
    if problem:
        row["current_status"] = problem
        if compare_audit:
            row["audit_status"] = problem
        return row
    # Eligibility uses only availability of the comparison rows. No target values
    # enter either model. Both forecasts are frozen before the first score.
    forecasts = {}
    if compare_audit:
        forecasts["audit"] = audit_forecast(history, targets, zone)
        row["audit_status"] = "scored"
    prediction = current_forecast(history, targets, zone)
    if prediction is None:
        if all(cutoff - i * STEP in history for i in range(model.MIN_ROWS)):
            raise ValueError(f"Unexpected model abstention on {day}")
        row["current_status"] = "gap_in_latest_192"
    else:
        forecasts["current"] = prediction
        row["current_status"] = "scored"
    if not forecasts:
        return row
    for name, lag in [("daily", 1), ("weekly", 7)]:
        forecasts[name] = [history[t - lag * DAY] for t in targets]
    actual = [values[t] for t in targets]
    for name, prediction in forecasts.items():
        for key, value in score(actual, prediction).items():
            row[f"{name}_{key}"] = value
    if "audit" in forecasts and "current" in forecasts:
        row["max_prediction_change_kw"] = max(abs(x - y) for x, y in zip(forecasts["audit"], forecasts["current"]))
    return row


def paired_mae(candidate, baseline):
    """Resample paired whole days. Positive differences favor WattWise."""
    x, y = np.array(candidate), np.array(baseline)
    if not len(x) or x.shape != y.shape:
        raise ValueError("Paired daily errors required")
    diff = y - x
    indices = np.random.default_rng(SEED).integers(0, len(x), size=(BOOTSTRAPS, len(x)))
    interval = np.percentile(diff[indices].mean(axis=1), [2.5, 97.5])
    return {"mae_reduction_kw": float(diff.mean()),
            "mae_reduction_pct": float(100 * diff.mean() / y.mean()) if y.mean() else None,
            "days_won": int((diff > 0).sum()), "days_tied": int((diff == 0).sum()),
            "paired_day_ci95_kw": interval.tolist()}


def summarize(rows, candidate):
    counts = Counter(r[candidate + "_status"] for r in rows)
    sample = [r for r in rows if r[candidate + "_status"] == "scored"]
    result = {"days": len(sample), "targets": len(sample) * 96, "day_counts": dict(counts)}
    if not sample:
        return result
    def daily(name, metric):
        return np.array([row[f"{name}_{metric}"] for row in sample])
    for name in (candidate, "weekly", "daily"):
        result[name] = {k: float(daily(name, k).mean())
                        for k in ("mae_kw", "peak_ae_kw", "energy_ae_kwh", "bias_kw",
                                  "peak_time_ae_min", "peak_within_15min")}
        result[name]["rmse_kw"] = float(np.sqrt(np.mean(daily(name, "rmse_kw") ** 2)))
        if name != candidate:
            result[f"vs_{name}"] = paired_mae(daily(candidate, "mae_kw"), daily(name, "mae_kw"))
    return result


def evaluate(raw):
    summaries, all_rows, row_counts = {}, [], {}
    for zone in (FIXED, ZoneInfo("Australia/Melbourne")):
        values, row_counts[str(zone)] = parse_sample(raw, zone)
        rows = [day_result(values, zone, START + i * DAY, zone == FIXED) for i in range(DAYS)]
        all_rows.extend(rows)
        if zone == FIXED:
            summaries["audit_fixed"] = summarize(rows, "audit")
            summaries["current_fixed"] = summarize(rows, "current")
            common = [r for r in rows if "max_prediction_change_kw" in r]
            summaries["common_fixed"] = {
                "days": len(common), "targets": 96 * len(common),
                "max_prediction_change_kw": max((r["max_prediction_change_kw"] for r in common), default=None),
                "audit": summarize(common, "audit"), "current": summarize(common, "current"),
            }
        else:
            summaries["current_melbourne"] = summarize(rows, "current")
        print(f"{zone} finished", flush=True)

    manifest = {
        "dataset": {"url": DATA_URL, "revision": REVISION, "sha256": digest(raw), "meter": "5",
                    "usage": "The source README requests citation. Input CSV is not included in the report.",
                    "citation": "Moraliyage et al., UNICON, HSI 2022, https://doi.org/10.1109/HSI55341.2022.9869498",
                    "cleaning": row_counts},
        "evaluation": {"first_midnight": START.isoformat(), "candidate_days": DAYS, "history_slots": HISTORY,
                       "step_minutes": 15, "minimum_history_fraction": .90, "current_continuous_slots": model.MIN_ROWS,
                       "horizon_slots": 96, "baseline_lag_hours": [24, 168],
                       "inputs": "Demand, weekday and local time. No weather, timetable or holiday inputs.",
                       "clock": "Interval ends. Fixed UTC+10 for replication. Melbourne sensitivity removes ambiguous "
                                "or nonexistent stamps and skips issue dates with 23 or 25 hours.",
                       "interval": "Paired whole-day percentile bootstrap, baseline MAE minus model MAE",
                       "resamples": BOOTSTRAPS, "seed": SEED},
        "audit_model": {"commit": "aa2bb85", "params": AUDIT_PARAMS, "rounds": 80},
        "current_model": {"params": model.PARAMS, "rounds": model.ROUNDS},
        "code_sha256_lf": {p.name: digest(p.read_bytes().replace(b"\r\n", b"\n"))
                           for p in [Path(__file__), Path(model.__file__)]},
        "python": platform.python_version(), "packages": {p: version(p) for p in ("lightgbm", "numpy", "scipy")},
    }
    return manifest, summaries, all_rows


def save_results(output, manifest, results, rows):
    output.mkdir(exist_ok=True, parents=True)
    fields = ["zone", "day", "issue_utc", "history_slots", "audit_status", "current_status"]
    fields += sorted(set().union(*(r.keys() for r in rows)) - set(fields))
    with (output / "daily.csv").open("w", encoding="utf8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    for name, payload in [("manifest", manifest), ("summary", results)]:
        (output / f"{name}.json").write_text(json.dumps(payload, indent=2, sort_keys=True, allow_nan=False) + "\n",
                                              encoding="utf-8", newline="\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=SOURCE)
    parser.add_argument("--download", action="store_true", help="Fetch the pinned sample only if absent")
    parser.add_argument("--output", type=Path, default=OUTPUT)
    args = parser.parse_args()
    try:
        raw = source_bytes(args.input, args.download)
    except ValueError as exc:
        parser.error(str(exc))
    manifest, results, rows = evaluate(raw)
    save_results(args.output, manifest, results, rows)
    for name in ["audit_fixed", "current_fixed", "current_melbourne"]:
        result = results[name]
        print(name, result["days"], "days,", result["targets"], "targets", result.get("vs_weekly"))


if __name__ == "__main__":
    main()
