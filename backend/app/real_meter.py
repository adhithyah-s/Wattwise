"""One real meter, end to end: ingestion -> forecast -> waste flag -> plan -> verification.

Source: UNICON open dataset (Moraliyage et al., HSI 2022, https://doi.org/10.1109/HSI55341.2022.9869498),
La Trobe University meter 5, 15-minute demand in kW, 29 Jul to 23 Oct 2019 (8,272 of 8,352 intervals present).
File: scenarios/real/unicon_meter5.csv (a slice of data/nmi_consumption_sub.csv at commit 40173d7).

The readings are real. They are replayed onto the simulation clock: each simulation date maps to the real
date with the same weekday (a fixed offset of 2,611 days, a whole number of weeks), so the demo day,
Thursday 10 Dec 2026, shows Thursday 17 Oct 2019. Only readings up to the simulation clock are ingested.

Pipeline, all on the ingested rows (never the file directly):
1. Ingest: each replayed row passes the same checks as device data (15-minute boundary, not in the future,
   plausible kW range, idempotent by interval) into the `real_readings` table.
2. Forecast: LightGBM (main + 10th/90th percentile models) trained only on days before the forecast day.
   Inputs: time of day, weekday, weekend, the reading one week earlier and one day earlier.
   Evaluated on the last full held-out week against the same-time-last-week baseline.
3. Waste flag: after-hours intervals (before 07:00, after 19:00, weekends) where demand is above this meter's
   learned after-hours base load (20th percentile of the past four weeks' after-hours readings) plus 15%.
4. Plan: keep running vs. a setback of the after-hours excess to the base load for the rest of tonight,
   priced with the time-of-day tariff and carbon profile.
5. Verification: a replayed meter cannot be switched, so no saving is claimed. Instead the panel shows how a
   saving would be verified: measured demand against the forecast counterfactual after an approved action.
"""
import csv
import math
from datetime import datetime, timedelta
from functools import lru_cache

import numpy as np

from . import tod
from .simulator import IST, STEP
from .storage import ROOT

DATA = ROOT / "scenarios" / "real" / "unicon_meter5.csv"
METER = "latrobe-meter-5"
NAME = "La Trobe University meter 5 (real, UNICON open data)"
OFFSET = timedelta(days=2611)  # 373 weeks: 2026-12-10 (Thu) -> 2019-10-17 (Thu)
CITATION = "UNICON: Moraliyage et al., HSI 2022, doi:10.1109/HSI55341.2022.9869498, github.com/CDAC-lab/UNICON @40173d7"
MAX_KW = 400.0
AFTER_HOURS = (7 * 60, 19 * 60)
# Table: real_readings (see storage.SCHEMA).


@lru_cache(maxsize=1)
def raw():
    """The real readings, keyed by their own (naive, Melbourne local) timestamp."""
    with open(DATA, encoding="utf-8") as stream:
        return [(datetime.fromisoformat(r["timestamp"]), float(r["demand_kw"])) for r in csv.DictReader(stream)]


def to_sim(t):
    return (t + OFFSET).replace(tzinfo=IST)


def to_real(t):
    return t.astimezone(IST).replace(tzinfo=None) - OFFSET


def after_hours(t):
    m = t.hour * 60 + t.minute
    return t.weekday() >= 5 or m < AFTER_HOURS[0] or m >= AFTER_HOURS[1]


def validate(t, kw, now):
    if t.minute % 15 or t.second:
        return "interval_end must fall on a 15-minute boundary"
    if t > now + timedelta(minutes=5):
        return "interval_end is in the future"
    if kw is None or not math.isfinite(kw) or not 0 <= kw <= MAX_KW:
        return f"Power outside 0-{MAX_KW:.0f} kW for this meter"
    return None


def ingest(db, now):
    """Replay every real reading up to the simulation clock through the ingestion checks."""
    # A read-only database connection (PostgreSQL reads) keeps the validated replay in memory instead.
    writable = not type(db).__module__.endswith("postgres")
    have = {r[0] for r in db.execute("SELECT interval_end FROM real_readings WHERE meter=?", (METER,))}
    memory = []
    summary = {"accepted": 0, "duplicates": 0, "rejected": 0}
    received = now.isoformat()
    for t_real, kw in raw():
        t = to_sim(t_real)
        if t > now:
            break
        key = t.isoformat()
        if key in have:
            summary["duplicates"] += 1
            continue
        if validate(t, kw, now):
            summary["rejected"] += 1
            continue
        if writable:
            db.execute("INSERT INTO real_readings VALUES (?,?,?,?,?)", (METER, key, kw, "replay:unicon", received))
        else:
            memory.append((t, kw))
        summary["accepted"] += 1
    rows = [(datetime.fromisoformat(r[0]), r[1]) for r in db.execute(
        "SELECT interval_end, kw FROM real_readings WHERE meter=? AND interval_end<=? ORDER BY interval_end",
        (METER, now.isoformat()))]
    if memory:
        rows = sorted(rows + memory)
    summary["stored"] = len(rows)
    return rows, summary


def _features(series, t):
    m = t.hour * 60 + t.minute
    week = series.get(t - timedelta(weeks=1))
    day = series.get(t - timedelta(days=1))
    return [m, t.weekday(), int(t.weekday() >= 5), math.nan if week is None else week, math.nan if day is None else day]


FEATURES = ["time of day", "weekday", "weekend", "same time last week", "same time yesterday"]


def _fit(X, y, alpha=None):
    import lightgbm as lgb
    params = {"objective": "regression" if alpha is None else "quantile", "learning_rate": 0.08, "num_leaves": 15,
              "min_data_in_leaf": 8, "seed": 7, "num_threads": 1, "verbosity": -1, "deterministic": True}
    if alpha is not None:
        params["alpha"] = alpha
    return lgb.train(params, lgb.Dataset(np.array(X, dtype=float), np.array(y, dtype=float)), num_boost_round=120)


def _xy(series, rows):
    return np.array([_features(series, t) for t, _ in rows], dtype=float), np.array([kw for _, kw in rows], dtype=float)


def _trio(X, y):
    return _fit(X, y), _fit(X, y, 0.1), _fit(X, y, 0.9)


def _margin(models, X, y, level=0.8):
    """Split-conformal (CQR) widening: the level-quantile of how far observations fall outside the band."""
    _, lo, hi = (m.predict(X, num_threads=1) for m in models)
    e = np.maximum(lo - y, y - hi)
    n = len(e)
    return float(np.quantile(e, min(1.0, math.ceil((n + 1) * level) / n)))


@lru_cache(maxsize=8)
def _models(day_key, rows_key):
    """Train on every complete interval before `day_key` (simulation date). Cached per forecast day.
    Evaluation is honest: fit on earlier weeks, calibrate the interval on the next week, test on the last week."""
    rows = _ROWS[rows_key]
    series = dict(rows)
    cutoff = datetime.fromisoformat(day_key).replace(tzinfo=IST)
    usable = [(t, kw) for t, kw in rows if t < cutoff and series.get(t - timedelta(weeks=1)) is not None]
    test_start, cal_start = cutoff - timedelta(weeks=1), cutoff - timedelta(weeks=2)
    fit = [r for r in usable if r[0] < cal_start]
    cal = [r for r in usable if cal_start <= r[0] < test_start]
    test = [r for r in usable if r[0] >= test_start]
    evaluation = None
    if len(fit) > 96 * 7 and cal and test:
        trio = _trio(*_xy(series, fit))
        q = _margin(trio, *_xy(series, cal))
        Xt, actual = _xy(series, test)
        pred, lo, hi = (m.predict(Xt, num_threads=1) for m in trio)
        base = np.array([series[t - timedelta(weeks=1)] for t, _ in test])
        mae, bmae = float(np.mean(np.abs(pred - actual))), float(np.mean(np.abs(base - actual)))
        evaluation = {"fit_end": cal_start.isoformat(), "calibration_week": cal_start.isoformat(),
                      "test_start": test_start.isoformat(), "test_end": cutoff.isoformat(), "intervals": len(test),
                      "model_mae_kw": round(mae, 2), "baseline_mae_kw": round(bmae, 2),
                      "improvement": round(1 - mae / bmae, 3) if bmae else None,
                      "interval_coverage_80_raw": round(float(np.mean((actual >= lo) & (actual <= hi))), 3),
                      "interval_coverage_80": round(float(np.mean((actual >= lo - q) & (actual <= hi + q))), 3),
                      "train_intervals": len(fit)}
    # Final models: all data before the cutoff; interval margin calibrated on the last week with models fitted before it.
    before = [r for r in usable if r[0] < test_start]
    q_final = _margin(_trio(*_xy(series, before)), *_xy(series, test)) if len(before) > 96 * 7 and test else 0.0
    X, y = _xy(series, usable)
    main, lo, hi = _trio(X, y)
    return {"main": main, "lo": lo, "hi": hi, "margin": q_final, "evaluation": evaluation,
            "train_start": usable[0][0].isoformat() if usable else None, "train_intervals": len(usable)}


_ROWS = {}


def view(db, now):
    rows, summary = ingest(db, now)
    if not rows:
        return {"available": False, "message": "No real readings exist for this simulation date."}
    series = dict(rows)
    day = now.replace(hour=0, minute=0, second=0, microsecond=0)
    key = (len(rows) // 96, rows[0][0].isoformat())
    _ROWS[key] = [(t, kw) for t, kw in rows if t < day]
    models = _models(day.isoformat(), key)
    targets = [day + STEP * (i + 1) for i in range(96)]
    # Forecast for the whole day uses only lags that are known at midnight (yesterday's readings are complete).
    known = {t: kw for t, kw in series.items() if t <= day}
    Xf = np.array([_features(known, t) for t in targets], dtype=float)
    pred, lo, hi = (models[k].predict(Xf, num_threads=1) for k in ("main", "lo", "hi"))
    contrib = models["main"].predict(Xf, num_threads=1, pred_contrib=True)
    points = []
    for i, t in enumerate(targets):
        a = series.get(t)
        points.append({"time": t.isoformat(), "actual": a, "predicted": round(float(pred[i]), 2),
                       "lo": round(float(min(lo[i], pred[i]) - models["margin"]), 2),
                       "hi": round(float(max(hi[i], pred[i]) + models["margin"]), 2),
                       "baseline": series.get(t - timedelta(weeks=1)), "after_hours": after_hours(t)})
    # Learned after-hours base load from the four weeks before today.
    past = [kw for t, kw in rows if day - timedelta(weeks=4) <= t < day and after_hours(t)]
    base = float(np.percentile(past, 20)) if past else None
    threshold = base * 1.15 if base else None
    latest_t, latest_kw = rows[-1]
    today = [p for p in points if p["actual"] is not None]
    flagged = [p for p in today if p["after_hours"] and threshold and p["actual"] > threshold]
    anomalies = [p for p in today if p["actual"] > p["hi"] * 1.05 or p["actual"] < p["lo"] * 0.95]
    remaining = [p for p in points if p["actual"] is None and p["after_hours"]]
    excess_kwh = sum(max(0.0, p["predicted"] - base) * 0.25 for p in remaining) if base else 0.0
    plans = [
        {"name": "Keep running", "kwh_saved": 0.0, "inr": 0.0, "co2_kg": 0.0, "note": "No change"},
        {"name": "Setback after-hours load to the learned base", "kwh_saved": round(excess_kwh, 1),
         "inr": round(sum(max(0.0, p["predicted"] - base) * 0.25 * tod.price(datetime.fromisoformat(p["time"]))
                          for p in remaining) if base else 0.0, 2),
         "co2_kg": round(sum(max(0.0, p["predicted"] - base) * 0.25 * tod.carbon(datetime.fromisoformat(p["time"]))
                             for p in remaining) if base else 0.0, 1),
         "note": f"Remaining after-hours intervals today: {len(remaining)}. Saving = forecast minus base load."},
    ]
    names = ["time of day", "weekday", "weekend", "same time last week", "same time yesterday"]
    shares = np.abs(contrib[:, :-1]).mean(axis=0)
    total = float(shares.sum()) or 1.0
    return {
        "available": True, "meter": METER, "name": NAME, "citation": CITATION,
        "real_time": to_real(latest_t).isoformat(), "real_note": "Melbourne local time in October 2019, replayed onto the simulation clock with the same weekday and time of day.",
        "ingestion": summary, "latest": {"time": latest_t.isoformat(), "kw": latest_kw},
        "forecast": {"issued": day.isoformat(), "points": points, "model": "LightGBM, 10th/50th/90th percentile, split-conformal calibrated", "margin_kw": round(models["margin"], 2),
                     "features": FEATURES, "train_start": models["train_start"], "train_intervals": models["train_intervals"],
                     "factors": [{"name": n, "share": round(float(s) / total, 3)} for n, s in zip(names, shares)]},
        "evaluation": models["evaluation"],
        "base_load_kw": round(base, 1) if base else None, "threshold_kw": round(threshold, 1) if threshold else None,
        "flag": {"active": bool(flagged and flagged[-1]["time"] == latest_t.isoformat()),
                 "intervals_today": len(flagged), "excess_kwh_today": round(sum((p["actual"] - base) * 0.25 for p in flagged), 1) if base else 0,
                 "anomalies_today": len(anomalies)},
        "plans": plans,
        "verification": "This is a replayed meter, so nothing can be switched and no saving is claimed. On a live meter, "
                        "an approved setback is verified by measured demand against this forecast counterfactual, interval by interval.",
    }


def summary_row(db, now):
    """Compact state for the digital twin."""
    try:
        v = view(db, now)
    except Exception:  # never break the twin because of the real-meter panel
        return None
    if not v.get("available"):
        return None
    return {"id": METER, "name": "Real meter (La Trobe, UNICON)", "kw": v["latest"]["kw"], "base_kw": v["base_load_kw"],
            "flag": v["flag"]["active"], "real": True}


