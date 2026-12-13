"""Align analyst forecasts on UTC interval ends before calculating simultaneous demand."""
import math
from datetime import datetime, timezone

from .account_model import HORIZON, STEP


def _align(points, times, weekly=False):
    if len(points) != HORIZON:
        return None
    values = {}
    for p in points:
        stamp = datetime.fromisoformat(p["interval_end" if weekly else "time"])
        if stamp.tzinfo is None or stamp in values:
            return None
        raw = p["baseline_kw" if weekly else "model"]
        if raw in (None, "") or not math.isfinite(float(raw)) or float(raw) < 0:
            return None
        kw = float(raw)
        base = kw if weekly else p["baseline"]
        values[stamp.astimezone(timezone.utc)] = kw, base
    if set(times) != values.keys():
        return None
    return [values[t] for t in times]


def _peak(times, curve, zone):
    peak = max(curve)
    index = curve.index(peak)
    end = times[index]
    return {"kw": peak, "start_local": (end - STEP).astimezone(zone).isoformat(),
            "end_local": end.astimezone(zone).isoformat(), "interval_end_utc": end.isoformat(),
            "tied_intervals": curve.count(peak)}, index


def _campus_peak(rooms, times, curves, methods, totals, zone, limits):
    """Optional reductions are bounded by the room's eligible power and evidence window."""
    if not curves:
        return None
    peak, index = _peak(times, totals, zone)
    contributors = [{"room": key, "name": rooms[key]["name"], "kw": points[index][0],
                     "method": methods[key]} for key, points in curves.items()]
    peak.update(scope="campus" if len(curves) == len(rooms) else "covered_rooms",
                total_rooms=len(rooms), covered_rooms=len(curves), excluded_rooms=sorted(rooms.keys() - curves.keys()),
                contributors=sorted(contributors, key=lambda item: (-item["kw"], item["room"])),
                scenario=None)
    eligible = curves.keys() & limits.keys()
    if not eligible:
        return peak
    reduced = []
    for i, stamp in enumerate(times):
        cuts = []
        for key in eligible:
            limit = limits[key]
            if limit["start"] <= stamp - STEP and stamp <= limit["until"]:
                available = max(0., curves[key][i][0] - limit["idle_kw"])
                cuts.append(min(available, limit["switchable_kw"]))
        reduced.append(max(0., round(totals[i] - math.fsum(cuts), 3)))
    scenario, _ = _peak(times, reduced, zone)
    scenario.update(kind="hypothetical_empty_rooms", rooms=sorted(eligible),
                    windows=[{"room": k, "start": limits[k]["start"].isoformat(),
                              "until": limits[k]["until"].isoformat(), "max_kw": limits[k]["switchable_kw"]}
                             for k in sorted(eligible)],
                    peak_reduction_kw=round(peak["kw"] - scenario["kw"], 3),
                    energy_reduction_kwh=round(math.fsum(a - b for a, b in zip(totals, reduced)) * .25, 4))
    peak["scenario"] = scenario
    return peak


def summarize(rooms, issued, modelled, projection, tariff, zone, limits):
    """One set of covered rooms drives the chart, per-room metrics, totals and peak."""
    times = [issued + STEP * i for i in range(1, HORIZON + 1)] if issued else []
    weekly = {}
    for point in projection:
        weekly.setdefault(point["room"], []).append(point)
    curves, methods, results = {}, {}, []
    for key, room in rooms.items():
        fit = modelled.get(key)
        curve = _align(fit["points"], times) if fit else None
        if not curve:
            fit = None
            curve = _align(weekly.get(key, []), times, weekly=True)
        result = {"room": key, "name": room["name"], "slots": 0, "kwh": None,
                  "peak_kw": None, "peak_time": None, "method": None, "cost_inr": None,
                  "mae_model": fit and fit["mae_model"], "mae_baseline": fit and fit["mae_baseline"],
                  "test_rows": fit and fit["test_rows"]}
        if curve:
            curves[key] = curve
            methods[key] = "LightGBM" if fit else "Weekly baseline"
            demand = [kw for kw, _ in curve]
            kwh = math.fsum(demand) * .25
            maximum = max(demand)
            result.update(slots=len(curve), kwh=kwh, peak_kw=maximum,
                          peak_time=times[demand.index(maximum)].isoformat(),
                          method=methods[key], cost_inr=round(kwh * tariff, 2))
        results.append(result)
    series = []
    if curves:
        for i, stamp in enumerate(times):
            kw = math.fsum(curve[i][0] for curve in curves.values())
            baselines = [curve[i][1] for curve in curves.values()]
            series.append({"time": stamp.isoformat(), "model": round(kw, 3),
                           "baseline": None if None in baselines else round(math.fsum(baselines), 3)})
    peak = _campus_peak(rooms, times, curves, methods, [p["model"] for p in series], zone, limits)
    return results, series, peak
