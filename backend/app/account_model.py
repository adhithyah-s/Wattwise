"""Day-ahead forecast for an analysis account: one small LightGBM model per room, trained on that
campus's own readings and checked against the weekly baseline on the most recent readings."""
import hashlib
import json
import math
import threading
from collections import OrderedDict
from datetime import datetime, timedelta, timezone

STEP = timedelta(minutes=15)
MIN_ROWS = 192          # two days of 15-minute readings before a room gets a model
HORIZON = 96            # 24 hours ahead
PARAMS = {"objective": "regression", "verbosity": -1, "num_threads": 1, "seed": 7,
          "num_leaves": 15, "learning_rate": 0.1, "min_data_in_leaf": 8}
ROUNDS = 80
_cache = OrderedDict()
_cache_lock = threading.Lock()


def forget(owner):
    """Drop forecasts for a deleted campus from this process."""
    with _cache_lock:
        for item in list(_cache):
            if isinstance(item[0], tuple) and item[0][0] == owner:
                del _cache[item]


def _features(stamp, room, series, tables, zone, in_class, closed_day):
    start = (stamp - STEP).astimezone(zone)
    closed = bool(closed_day(tables, start.date()))
    week, day = series.get(stamp - timedelta(days=7)), series.get(stamp - timedelta(days=1))
    return [start.weekday(), start.hour * 60 + start.minute, float(in_class(tables, room, start) and not closed), float(closed),
            math.nan if week is None else week, math.nan if day is None else day]


def forecast(key, tables, readings, zone, in_class, closed_day, *, experiment=None):
    """Only forecast rooms with complete coverage through the campus issue time."""
    import lightgbm as lgb
    import numpy as np
    series = {}
    for r in readings:
        series.setdefault(r["room"], {})[datetime.fromisoformat(r["interval_end"]).astimezone(timezone.utc)] = float(r["kw"])
    if not series:
        return None
    issued = max(max(s) for s in series.values())
    if issued.minute % 15 or issued.second or issued.microsecond:
        return None
    result = {"issued": issued.isoformat(), "rooms": {}}
    required = {issued - STEP * i for i in range(MIN_ROWS)}
    schedule = hashlib.sha256(json.dumps(
        [str(zone), tables.get("calendar", []), tables.get("timetable", [])], sort_keys=True
    ).encode()).digest()
    for room, values in series.items():
        if len(values) < MIN_ROWS or not required.issubset(values):
            continue
        stamps = sorted(values)
        # Replacements can preserve row count, last timestamp and total kWh.
        # Include every actual model input, and reuse unaffected rooms.
        digest = hashlib.sha256()
        for stamp in stamps:
            digest.update(f"{stamp.isoformat()}={values[stamp]!r}\n".encode())
        cache_key = (key, room, schedule, digest.digest())
        if experiment is not None:
            cache_key += (experiment["digest"],)
        with _cache_lock:
            if cache_key in _cache:
                _cache.move_to_end(cache_key)
                result["rooms"][room] = _cache[cache_key]
                continue
        def features(t):
            base = _features(t, room, values, tables, zone, in_class, closed_day)
            if experiment is not None:
                temp = experiment["values"].get(t)
                base.extend([math.nan if temp is None else temp, float(temp is None)])
            return base
        x = np.array([features(t) for t in stamps], dtype=float)
        y = np.array([values[t] for t in stamps])
        cut = max(int(len(stamps) * 0.8), len(stamps) - 4 * 24 * 2)
        check = lgb.train(PARAMS, lgb.Dataset(x[:cut], label=y[:cut]), num_boost_round=ROUNDS)
        held = check.predict(x[cut:], num_threads=1)
        base = np.where(np.isnan(x[cut:, 4]), x[cut:, 5], x[cut:, 4])
        ok = ~np.isnan(base)
        model = lgb.train(PARAMS, lgb.Dataset(x, label=y), num_boost_round=ROUNDS)
        targets = [issued + STEP * (i + 1) for i in range(HORIZON)]
        fx = np.array([features(t) for t in targets], dtype=float)
        predicted = np.clip(model.predict(fx, num_threads=1), 0, None)
        result["rooms"][room] = {
            "points": [{"time": t.isoformat(), "model": round(float(p), 3),
                        "baseline": None if math.isnan(f[4]) else round(float(f[4]), 3)} for t, p, f in zip(targets, predicted, fx)],
            "mae_model": round(float(np.mean(np.abs(held - y[cut:]))), 3),
            "mae_baseline": round(float(np.mean(np.abs(base[ok] - y[cut:][ok]))), 3) if ok.any() else None,
            "test_rows": int(len(stamps) - cut), "train_rows": int(len(stamps)),
        }
        with _cache_lock:
            _cache[cache_key] = result["rooms"][room]
            while len(_cache) > 512:
                _cache.popitem(last=False)
    return result if result["rooms"] else None
