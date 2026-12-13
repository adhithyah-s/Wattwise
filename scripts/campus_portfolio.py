"""Combine compatible, explicitly supplied local impact JSON reports. No account access."""
import argparse
from decimal import Decimal
import json
from pathlib import Path
import unicodedata

from scripts.reconcile_follow_up import validate_snapshot


def _amounts(values):
    result = {}
    for unit in ("kwh", "inr", "kg"):
        amounts = [v.get(unit) if v else None for v in values]
        result[unit] = None if None in amounts else float(sum(Decimal(str(x)) for x in amounts))
    return result


def _coverage(reports, field):
    seen = sum(r[field]["intervals"] for r in reports)
    due = sum(r[field]["expected"] for r in reports)
    return dict(intervals=seen, expected=due, missing=due-seen,
                percent=round(100 * seen / due, 2) if due else None)


def portfolio(reports):
    if len(reports) < 2:
        raise ValueError("Provide at least two distinct campus snapshots.")
    labels = set()
    fields = ("origin", "method", "start", "end", "through", "timezone")
    selection = {k: reports[0][k] for k in fields}
    for r in reports:
        validate_snapshot(r)
        if r["partial"] or any(r[k] != v for k, v in selection.items()):
            raise ValueError("Use completed reports with the same dates, time zone, origin and method.")
        label = " ".join(unicodedata.normalize("NFKC", r["campus"]).casefold().split())
        if not label or label in labels:
            raise ValueError("Every campus needs a distinct, unambiguous name.")
        labels.add(label)

    campuses = [dict(campus=r["campus"], snapshot=r["snapshot"], rooms=len(r["rooms"]),
                     usage=r["usage"], coverage=r["coverage"], rate_version=r["factors"]["version"],
                     observed_peak_kw=r["peak"]["kw"] if r["peak"] else None)
                for r in reports]
    follow = [r["follow_up"] for r in reports]
    return dict(**selection, campuses=campuses, coverage=_coverage(reports, "coverage"),
                waste_coverage=_coverage(reports, "waste_coverage"),
                usage=_amounts([r["usage"] for r in reports]), waste=_amounts([r["waste"] for r in reports]),
                follow_up=dict(intervals=sum(f["intervals"] for f in follow),
                               missing=sum(f["missing"] for f in follow),
                               net=_amounts([f["net"] for f in follow])),
                basis="Sum of rounded campus totals. A missing campus value makes that unit unavailable. "
                      "Peak demand requires simultaneous measurements and is shown separately by campus.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reports", type=Path, nargs="+")
    args = parser.parse_args()
    try:
        result = portfolio([json.loads(p.read_text(encoding="utf-8-sig")) for p in args.reports])
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        parser.error(f"Cannot combine reports. {exc}")
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
