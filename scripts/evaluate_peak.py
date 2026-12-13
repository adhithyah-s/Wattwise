"""Local-only peak trial on the previously pinned UNICON file. No downloads."""
from collections import Counter
from datetime import datetime, time
from pathlib import Path
from statistics import mean
import json

from backend.app import peak_trial as trial
from scripts import evaluate_unicon as base

SPLIT = 240
METHODS = ("issued", "weekly", "median", "blend", "recent")


def error(actual, pair):
    idx, load = pair
    left, right = trial.window(idx)
    truth = trial.first_peak(actual)
    return {"minutes": abs(idx - truth) * 15, "kw": abs(load - max(actual)),
            "window_hit": int(left <= truth < right)}


def summary(rows, method):
    sample = [row[method] for row in rows]
    return {"days": len(sample), "minutes_mae": mean(x["minutes"] for x in sample),
            "peak_mae_kw": mean(x["kw"] for x in sample),
            "hits": {str(v): sum(x["minutes"] <= v for x in sample) for v in (15, 30, 60, 120)},
            "two_hour_window_hits": sum(x["window_hit"] for x in sample)}


def run(values, start, stop):
    rows, excluded = [], Counter()
    for i in range(start, stop):
        day = base.START + i * base.DAY
        issue = datetime.combine(day, time.min, base.FIXED).astimezone(base.UTC)
        targets = base.target_times(issue)
        history = base.select_window(values, issue)
        problem = base.exclusion(history, issue, targets, values)
        if problem:
            excluded[problem] += 1
            continue
        curve = base.current_forecast(history, targets, base.FIXED)
        if not curve:
            excluded["missing_recent_slots"] += 1
            continue
        estimates, count = trial.candidates(history, issue, base.FIXED, curve)
        weekly = [history[t - 7 * base.DAY] for t in targets]
        estimates["weekly"] = trial.first_peak(weekly), max(weekly)
        # Use the incumbent on days with fewer than three completed comparable histories.
        actual = [values[t] for t in targets]
        rows.append({"date": day.isoformat(), "comparable_days": count,
                     **{m: error(actual, estimates.get(m, estimates["issued"])) for m in METHODS}})
    return rows, dict(excluded)


def evaluate():
    data = base.source_bytes(base.SOURCE, False)
    values, _ = base.parse_sample(data, base.FIXED)
    dev, excluded = run(values, 0, SPLIT)
    comparisons = {name: summary(dev, name) for name in METHODS}
    # Pick once on earlier dates using equally weighted relative timing and magnitude error.
    def loss(name):
        return sum(comparisons[name][key] / max(1e-9, comparisons["issued"][key])
                   for key in ("minutes_mae", "peak_mae_kw"))
    chosen = min(METHODS[2:], key=loss)
    final, skipped = run(values, SPLIT, base.DAYS)
    scores = {name: summary(final, name) for name in ("issued", "weekly", chosen)}
    c, incumbent = scores[chosen], scores["issued"]
    checks = {"paired_days": len(final) >= 28,
              "timing": c["minutes_mae"] <= .70 * incumbent["minutes_mae"],
              "magnitude": c["peak_mae_kw"] <= .90 * incumbent["peak_mae_kw"],
              "within_15": c["hits"]["15"] > max(incumbent["hits"]["15"], scores["weekly"]["hits"]["15"])}
    return dict(meter=base.ROOM, sha256=base.digest(data), clock="UTC+10",
                first_test_day=str(base.START + base.DAY * SPLIT), development=comparisons,
                development_exclusions=excluded, selected=chosen, test=scores, test_exclusions=skipped,
                fallback_days=sum(row["comparable_days"] < 3 for row in final), checks=checks,
                meets_all_targets=all(checks.values()), auto_promote=False,
                timing_difference=base.paired_mae([x[chosen]["minutes"] for x in final],
                                                  [x["issued"]["minutes"] for x in final])["paired_day_ci95_kw"])


if __name__ == "__main__":
    print(json.dumps(evaluate(), indent=2, sort_keys=True, allow_nan=False))
