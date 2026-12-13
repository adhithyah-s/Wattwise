"""Experimental daily peak statistics. Never change a 96-point operational forecast."""
from datetime import datetime, timedelta, timezone
from math import isfinite
from statistics import median

from .account_model import STEP, HORIZON

DAY = timedelta(days=1)
UTC = timezone.utc
WINDOW = 8  # Two hours, beginning at an interval start.


def window(index):
    start = max(0, min(index - WINDOW // 2, HORIZON - WINDOW))
    return start, start + WINDOW


def first_peak(values):
    return values.index(max(values))


def candidates(history, issued, zone, curve):
    """Pair the maximum of the issued curve with robust statistics from comparable days."""
    if len(curve) != HORIZON or not all(isfinite(v) and v >= 0 for v in curve):
        raise ValueError("Expected a complete 24-hour curve")
    if issued.tzinfo is None:
        raise ValueError("An aware issue time is required")
    issued = issued.astimezone(UTC)
    local = issued.astimezone(zone)
    if (local.hour or local.minute or local.second or local.microsecond
            or (issued + DAY).astimezone(zone).hour != 0):
        raise ValueError("Choose local midnight before a full 96-slot day")
    current = first_peak(curve), max(curve)
    samples = []
    for lag in range(1, 29):
        base = issued - DAY * lag
        stamp = base.astimezone(zone)
        if (stamp.weekday() < 5) != (local.weekday() < 5) or stamp.hour or stamp.minute:
            continue
        if (base + DAY).astimezone(zone).hour:
            continue
        series = [history.get(base + STEP * i) for i in range(1, HORIZON + 1)]
        if any(value is None or not isfinite(value) or value < 0 for value in series):
            continue
        samples.append((first_peak(series), max(series)))
    results = {"issued": current}
    if len(samples) < 3:
        return results, len(samples)
    mid = int(median([i for i, _ in samples]))
    load = median([v for _, v in samples])
    # A separate peak estimate never substitutes a synthetic point into the load curve.
    results["median"] = mid, load
    results["blend"] = round(.75 * mid + .25 * current[0]), .5 * (load + current[1])
    results["recent"] = int(median([i for i, _ in samples[:5]])), median([v for _, v in samples[:5]])
    return results, len(samples)
