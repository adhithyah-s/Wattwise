"""Day-ahead forecast for an analysis account: one small LightGBM model per room, trained on that
campus's own readings and checked against the weekly baseline on the most recent readings."""
import math
from collections import OrderedDict
from datetime import datetime, timedelta, timezone

STEP = timedelta(minutes=15)
MIN_ROWS = 192          # two days of 15-minute readings before a room gets a model
HORIZON = 96            # 24 hours ahead
PARAMS = {"objective": "regression", "verbosity": -1, "num_threads": 1, "seed": 7,
          "num_leaves": 15, "learning_rate": 0.1, "min_data_in_leaf": 8}
ROUNDS = 80
_cache = OrderedDict()


def _features(stamp, room, series, tables, zone, in_class, closed_day):
    start = (stamp - STEP).astimezone(zone)
    closed = bool(closed_day(tables, start.date()))
    week, day = series.get(stamp - timedelta(days=7)), series.get(stamp - timedelta(days=1))
    return [start.weekday(), start.hour * 60 + start.minute, float(in_class(tables, room, start) and not closed), float(closed),
            math.nan if week is None else week, math.nan if day is None else day]


def forecast(key, tables, readings, zone, in_class, closed_day):
    """Returns per-room 24-hour forecasts plus held-out error, or None when no room has two days of readings.
    `key` identifies the data version so repeated dashboard polls reuse the trained models."""
    if key in _cache:
        _cache.move_to_end(key)
        return _cache[key]
    import lightgbm as lgb
    import numpy as np
    series = {}
    for r in readings:
        series.setdefault(r["room"], {})[datetime.fromisoformat(r["interval_end"]).astimezone(timezone.utc)] = float(r["kw"])
    if not series:
        return None
    issued = max(max(s) for s in series.values())
    result = {"issued": issued.isoformat(), "rooms": {}}
    for room, values in series.items():
        stamps = sorted(values)
        if len(stamps) < MIN_ROWS:
            continue
        x = np.array([_features(t, room, values, tables, zone, in_class, closed_day) for t in stamps], dtype=float)
        y = np.array([values[t] for t in stamps])
        cut = max(int(len(stamps) * 0.8), len(stamps) - 4 * 24 * 2)
        check = lgb.train(PARAMS, lgb.Dataset(x[:cut], label=y[:cut]), num_boost_round=ROUNDS)
        held = check.predict(x[cut:], num_threads=1)
        base = np.where(np.isnan(x[cut:, 4]), x[cut:, 5], x[cut:, 4])
        ok = ~np.isnan(base)
        model = lgb.train(PARAMS, lgb.Dataset(x, label=y), num_boost_round=ROUNDS)
        targets = [issued + STEP * (i + 1) for i in range(HORIZON)]
        fx = np.array([_features(t, room, values, tables, zone, in_class, closed_day) for t in targets], dtype=float)
        predicted = np.clip(model.predict(fx, num_threads=1), 0, None)
        result["rooms"][room] = {
            "points": [{"time": t.isoformat(), "model": round(float(p), 3),
                        "baseline": None if math.isnan(f[4]) else round(float(f[4]), 3)} for t, p, f in zip(targets, predicted, fx)],
            "mae_model": round(float(np.mean(np.abs(held - y[cut:]))), 3),
            "mae_baseline": round(float(np.mean(np.abs(base[ok] - y[cut:][ok]))), 3) if ok.any() else None,
            "test_rows": int(len(stamps) - cut), "train_rows": int(len(stamps)),
        }
    if not result["rooms"]:
        result = None
    _cache[key] = result
    while len(_cache) > 32:
        _cache.popitem(last=False)
    return result
