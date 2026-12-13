"""Day-ahead demand forecasting: weekly baseline and per-room LightGBM.

Inputs known at issue time only: weekday and time of day, the verified timetable (scheduled use),
the verified academic calendar (instructional day, assessment day), the temperature forecast and
the observed load one week earlier. Observed occupancy and measured weather are never inputs.
"""
import json
from datetime import timedelta
import threading
from functools import lru_cache
from pathlib import Path

from .simulator import (HISTORY_START, MIDNIGHT, ROOMS, STEP, assessment, forecast_temperature, historical_kw,
                        instructional, minutes, scheduled)

WEEK = timedelta(days=7)
VERSION = "lightgbm-v2-timetable-calendar"
FEATURES = ["weekday", "time_of_day", "timetable_scheduled", "temperature_forecast", "load_week_ago",
            "instructional_day", "assessment_day"]
GROUPS = {"weekday": "Academic calendar", "instructional_day": "Academic calendar", "assessment_day": "Academic calendar",
          "timetable_scheduled": "Timetable", "time_of_day": "Time of day", "temperature_forecast": "Weather forecast",
          "load_week_ago": "Past load (same time last week)"}


def features(room, target, weekly_load):
    t = target - STEP
    return [t.weekday(), minutes(t), int(scheduled(room,t)), forecast_temperature(t), weekly_load,
            int(instructional(t)), int(assessment(t))]


def metrics(actual, predicted):
    """MAE, RMSE, CV-RMSE and sMAPE (kW-based) for one evaluation window."""
    import numpy as np
    a, p = np.asarray(actual, float), np.asarray(predicted, float)
    err = a - p
    rmse = float(np.sqrt(np.mean(err ** 2)))
    denom = np.abs(a) + np.abs(p)
    smape = float(np.mean(np.where(denom > 0, 2 * np.abs(err) / np.where(denom > 0, denom, 1), 0)))
    return {"mae_kw": float(np.mean(np.abs(err))), "rmse_kw": rmse,
            "cv_rmse": rmse / float(np.mean(a)) if np.mean(a) else None, "smape": smape}


def dataset(room):
    x, y, baseline, times = [], [], [], []
    t = HISTORY_START + WEEK + STEP
    while t <= MIDNIGHT:
        lag = historical_kw(room, t - WEEK)
        x.append(features(room, t, lag))
        y.append(historical_kw(room, t))
        baseline.append(lag)
        times.append(t)
        t += STEP
    return x, y, baseline, times


PARAMS = {"objective": "regression", "verbosity": -1, "num_threads": 1, "seed": 42,
          "num_leaves": 15, "learning_rate": 0.12, "min_data_in_leaf": 10}
ROUNDS = 65
FOLDS = 3  # rolling-origin: each of the last 3 weeks is forecast by a model trained only on earlier weeks


_TRAINING = threading.Lock()


def train():
    """The trained models, built once. A lock stops the start-up warm-up and a first request training twice."""
    with _TRAINING:
        return _train()


def warm_up():
    train(); quantile_models()


@lru_cache(maxsize=1)
def _exported():
    """Models staged by deployment/prepare.py for the hosted build, or None when running from source."""
    exported = Path(__file__).with_name("trained.json")
    if not exported.is_file():
        return None
    data = json.loads(exported.read_text())
    return data if data["evaluation"].get("model") == VERSION else None


def _boosters(texts):
    """The exact LightGBM boosters from their saved text, or None when LightGBM is not installed."""
    if not texts:
        return None
    try:
        import lightgbm as lgb
    except ImportError:
        return None
    return {key: lgb.Booster(model_str=text) for key, text in texts.items()}


@lru_cache(maxsize=1)
def _train():
    data = _exported()
    if data:
        boosters = _boosters(data.get("boosters"))
        if boosters:
            # Hosted build with LightGBM installed: the exact trained models, so TreeSHAP contributions work.
            return boosters, data["evaluation"]
        from .portable_model import Forest
        return {key: Forest(trees) for key, trees in data["models"].items()}, data["evaluation"]
    import lightgbm as lgb
    import numpy as np
    models, rooms = {}, {}
    week = 7 * 96
    campus = {}
    for key, room in ROOMS.items():
        x, y, baseline, times = dataset(room)
        x, y, baseline = np.asarray(x, float), np.asarray(y, float), np.asarray(baseline, float)
        folds = []
        for k in range(FOLDS, 0, -1):
            cut, stop = len(y) - k * week, len(y) - (k - 1) * week
            fold_model = lgb.train(PARAMS, lgb.Dataset(x[:cut], label=y[:cut]), num_boost_round=ROUNDS)
            pred = fold_model.predict(x[cut:stop], num_threads=1)
            folds.append({"test_from": (times[cut] - STEP).isoformat(), "test_through": times[stop - 1].isoformat(),
                          "train_rows": cut, "model": metrics(y[cut:stop], pred),
                          "baseline": metrics(y[cut:stop], baseline[cut:stop])})
            fold_sum = campus.setdefault(k, {"actual": np.zeros(stop - cut), "model": np.zeros(stop - cut),
                                             "baseline": np.zeros(stop - cut)})
            fold_sum["actual"] += y[cut:stop]
            fold_sum["model"] += pred
            fold_sum["baseline"] += baseline[cut:stop]
        cutoff = len(y) - week
        model = lgb.train(PARAMS, lgb.Dataset(x[:cutoff], label=y[:cutoff]), num_boost_round=ROUNDS)
        models[key] = model
        held = folds[-1]
        lo, hi = (q.predict(x[cutoff:], num_threads=1) for q in quantile_models()[key]) if quantile_models() else (None, None)
        raw_coverage = float(np.mean((y[cutoff:] >= lo) & (y[cutoff:] <= hi))) if lo is not None else None
        # Split-conformal calibration (CQR): quantile models trained on the weeks before the calibration week,
        # scored on that week, give the widening q that makes the band reach 80% on unseen data.
        cal = cutoff - week
        cal_lo, cal_hi = (lgb.train({**PARAMS, "objective": "quantile", "alpha": a}, lgb.Dataset(x[:cal], label=y[:cal]),
                                    num_boost_round=ROUNDS).predict(x[cal:cutoff], num_threads=1) for a in (0.1, 0.9))
        scores = np.maximum(cal_lo - y[cal:cutoff], y[cal:cutoff] - cal_hi)
        level = min(1.0, np.ceil((len(scores) + 1) * 0.8) / len(scores))
        conformal_q = max(0.0, float(np.quantile(scores, level)))
        coverage = (float(np.mean((y[cutoff:] >= lo - conformal_q) & (y[cutoff:] <= hi + conformal_q)))
                    if lo is not None else None)
        rooms[key] = {"baseline_mae_kw": held["baseline"]["mae_kw"], "model_mae_kw": held["model"]["mae_kw"],
                      "model_rmse_kw": held["model"]["rmse_kw"], "baseline_rmse_kw": held["baseline"]["rmse_kw"],
                      "model_cv_rmse": held["model"]["cv_rmse"], "baseline_cv_rmse": held["baseline"]["cv_rmse"],
                      "model_smape": held["model"]["smape"], "baseline_smape": held["baseline"]["smape"],
                      "interval_coverage_80": coverage, "interval_coverage_80_uncalibrated": raw_coverage,
                      "conformal_q_kw": conformal_q, "train_rows": cutoff, "test_rows": len(y) - cutoff,
                      "folds": folds,
                      "cv_mean": {"model_mae_kw": float(np.mean([f["model"]["mae_kw"] for f in folds])),
                                  "baseline_mae_kw": float(np.mean([f["baseline"]["mae_kw"] for f in folds]))}}
    split = MIDNIGHT - WEEK
    ablation = _ablation(np, lgb)
    last = campus[1]
    residual = last["actual"] - last["model"]
    campus_residual = {"q10_kw": float(np.quantile(residual, 0.1)), "q90_kw": float(np.quantile(residual, 0.9))}
    campus_folds = [{"fold": FOLDS - k + 1, "model": metrics(v["actual"], v["model"]), "baseline": metrics(v["actual"], v["baseline"])}
                    for k, v in sorted(campus.items(), reverse=True)]
    return models, {"rooms": rooms, "campus_folds": campus_folds, "ablation": ablation, "campus_residual": campus_residual,
                    "train_from": (HISTORY_START + WEEK + STEP).isoformat(), "train_through": split.isoformat(),
                    "test_from": (split + STEP).isoformat(), "test_through": MIDNIGHT.isoformat(), "model": VERSION,
                    "features": FEATURES, "folds": FOLDS, "interval": "80% (LightGBM quantile models, alpha 0.1 and 0.9, widened by split-conformal calibration)",
                    "data_note": ("Evaluated on synthetic data generated from the same timetable, calendar and temperature "
                                  "functions that the model uses as inputs, plus seeded noise and unmodelled behaviour. "
                                  "Errors therefore measure how well the model recovers the generator, not real-world "
                                  "accuracy. Validate on real meter data (e.g. via /api/ingest) before relying on them.")}


SCHEDULE_FEATURES = ("timetable_scheduled", "instructional_day", "assessment_day")


def _ablation(np, lgb):
    """Held-out-week error with and without the timetable and calendar inputs.

    Same rooms, weeks, parameters and test week as the main evaluation; the only change is that the
    second model never sees the timetable or the academic calendar. Shows how much the schedule data adds."""
    keep = [i for i, name in enumerate(FEATURES) if name not in SCHEDULE_FEATURES]
    week = 7 * 96
    sums, per_room = {}, {}
    for key, room in ROOMS.items():
        x, y, baseline, _ = dataset(room)
        x, y, baseline = np.asarray(x, float), np.asarray(y, float), np.asarray(baseline, float)
        cut = len(y) - week
        preds = {"with_schedule": lgb.train(PARAMS, lgb.Dataset(x[:cut], label=y[:cut]), num_boost_round=ROUNDS)
                                     .predict(x[cut:], num_threads=1),
                 "without_schedule": lgb.train(PARAMS, lgb.Dataset(x[:cut][:, keep], label=y[:cut]), num_boost_round=ROUNDS)
                                        .predict(x[cut:][:, keep], num_threads=1),
                 "baseline": baseline[cut:]}
        per_room[key] = {name: metrics(y[cut:], p) for name, p in preds.items()}
        sums.setdefault("actual", np.zeros(week))
        sums["actual"] += y[cut:]
        for name, p in preds.items():
            sums.setdefault(name, np.zeros(week))
            sums[name] += p
    campus = {name: metrics(sums["actual"], sums[name]) for name in ("with_schedule", "without_schedule", "baseline")}
    worse = campus["without_schedule"]["mae_kw"] / campus["with_schedule"]["mae_kw"] - 1
    return {"campus": campus, "rooms": per_room, "removed_features": list(SCHEDULE_FEATURES),
            "mae_increase_without_schedule": worse,
            "note": ("Both models use the same weeks, parameters and held-out week. The second never sees the timetable "
                     "or academic calendar. The data is simulated from that timetable, so this shows the pipeline uses "
                     "the schedule correctly, not real-world accuracy.")}


@lru_cache(maxsize=1)
def quantile_models():
    """Per-room LightGBM quantile models (10th and 90th percentile) for 80% prediction intervals."""
    try:
        import lightgbm as lgb
        import numpy as np
    except ImportError:
        return None
    data = _exported()
    if data and data.get("quantiles"):
        # Shipped with the hosted build, so a cold start loads them instead of training 14 models.
        return {key: tuple(lgb.Booster(model_str=text) for text in pair) for key, pair in data["quantiles"].items()}
    result = {}
    for key, room in ROOMS.items():
        x, y, _, _ = dataset(room)
        cutoff = len(y) - 7 * 96
        x, y = np.asarray(x[:cutoff], float), np.asarray(y[:cutoff], float)
        result[key] = tuple(lgb.train({**PARAMS, "objective": "quantile", "alpha": a}, lgb.Dataset(x, label=y),
                                      num_boost_round=ROUNDS) for a in (0.1, 0.9))
    return result


def lag_series(db, run, key, targets):
    past = {r[0]: r[1] for r in db.execute(
        "SELECT time,kw FROM simulation_readings WHERE run=? AND room=? AND time BETWEEN ? AND ?",
        (run,key,(targets[0]-WEEK).isoformat(),(targets[-1]-WEEK).isoformat()))}
    return [past.get((t-WEEK).isoformat()) for t in targets]


def predict(db, run, key, targets):
    """Predictions for target intervals using only inputs available a day ahead."""
    models, _ = train()
    room = ROOMS[key]
    lags = lag_series(db, run, key, targets)
    x = [features(room,t,float("nan") if lag is None else lag) for t,lag in zip(targets,lags,strict=True)]
    return [max(0,p) for p in models[key].predict(x,num_threads=1)], lags, x


def interval(key, x):
    quantiles = quantile_models()
    if not quantiles:
        return None, None
    lo, hi = (q.predict(x, num_threads=1) for q in quantiles[key])
    q = train()[1]["rooms"][key].get("conformal_q_kw", 0.0)
    return [max(0, v - q) for v in lo], [max(0, v + q) for v in hi]


def save(db, run, now):
    targets = [now + STEP * n for n in range(1,97)]
    result = {}
    for key in ROOMS:
        predictions, lags, x = predict(db, run, key, targets)
        lo, hi = interval(key, x)
        result[key] = [{"time":t.isoformat(),"kw":round(p,3),"baseline_kw":lag,
                        "lo_kw":round(min(lo[i], p),3) if lo else None,"hi_kw":round(max(hi[i], p),3) if hi else None}
                       for i,(t,p,lag) in enumerate(zip(targets,predictions,lags))]
    db.execute("INSERT INTO forecasts VALUES (?,?,?)", (run,now.isoformat(),json.dumps(result)))


def contributions(db, run, key, now):
    """Average contribution (kW) of each input group to the next-day forecast for one room."""
    models, _ = train()
    model = models[key]
    if not hasattr(model, "predict") or type(model).__name__ == "Forest":
        return None
    import numpy as np
    targets = [now + STEP * n for n in range(1,97)]
    _, _, x = predict(db, run, key, targets)
    contrib = model.predict(np.asarray(x, dtype=float), pred_contrib=True, num_threads=1)
    mean = contrib.mean(axis=0)
    mean_abs = np.abs(contrib[:, :-1]).mean(axis=0)
    groups = {}
    for name, value, magnitude in zip(FEATURES, mean[:-1], mean_abs):
        g = groups.setdefault(GROUPS[name], {"group":GROUPS[name],"mean_kw":0.0,"mean_abs_kw":0.0,"features":[]})
        g["mean_kw"] += float(value)
        g["mean_abs_kw"] += float(magnitude)
        g["features"].append(name)
    return {"base_kw": float(mean[-1]), "groups": sorted(groups.values(), key=lambda g: -g["mean_abs_kw"]),
            "method": "LightGBM TreeSHAP feature contributions averaged over the 96 forecast intervals"}


def predicted_waste(room, series):
    """Intervals where the forecast expects load above idle while the timetable and calendar expect no use."""
    windows, total = [], 0.0
    for point in series:
        from datetime import datetime
        t = datetime.fromisoformat(point["time"])
        excess = point["kw"] - room["idle_kw"]
        if excess > 0.15 and not scheduled(room, t - STEP) and not all(d["essential"] for d in room["equipment"]):
            total += excess * 0.25
            if windows and windows[-1]["end"] == (t - STEP).isoformat():
                windows[-1]["end"] = point["time"]
                windows[-1]["kwh"] += excess * 0.25
            else:
                windows.append({"start": (t - STEP).isoformat(), "end": point["time"], "kwh": excess * 0.25})
    for w in windows:
        w["kwh"] = round(w["kwh"], 3)
    return {"kwh": round(total, 3), "windows": windows}
