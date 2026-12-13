"""Check an impact JSON snapshot against another meter CSV. No app, DB or network."""
import argparse
from collections import defaultdict
import csv
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from hashlib import sha256
import json
from pathlib import Path

STEP = timedelta(minutes=15)
UNITS = ("kwh", "inr", "kg")


def stamp(value, *, quarter=False):
    t = datetime.fromisoformat(value)
    if t.tzinfo is None:
        raise ValueError("A UTC offset is required.")
    t = t.astimezone(timezone.utc)
    if quarter and (t.minute % 15 or t.second or t.microsecond):
        raise ValueError("Meter data must use quarter-hour ends.")
    return t


def number(raw):
    value = Decimal(str(raw))
    if not value.is_finite() or value < 0:
        raise ValueError("Power and factors must be finite and non-negative.")
    return value


def meter(rows):
    values = {}
    for row in rows:
        room = row["room"].strip()
        key = room, stamp(row["interval_end"], quarter=True)
        if not room or key in values:
            raise ValueError("Invalid room or duplicate meter slot.")
        values[key] = number(row["kw"])
    return values


def totals(samples):
    if not samples:
        return None
    result = {}
    for index, unit in enumerate(UNITS):
        amounts = [s[index] for s in samples]
        result[unit] = (None if None in amounts else
                        float(sum(amounts).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)))
    return result


def validate_snapshot(report):
    fields = {k: v for k, v in report.items() if k != "snapshot"}
    digest = sha256(json.dumps(fields, sort_keys=True, allow_nan=False).encode()).hexdigest()[:24]
    if digest != report["snapshot"]:
        raise ValueError("Snapshot identifier and contents disagree.")
    if report["origin"] not in ("Analyst", "Synthetic example") or report["method"] != "impact-v3":
        raise ValueError("Requires an analyst or synthetic impact-v3 snapshot.")
    return digest


def reconcile(report, rows):
    digest = validate_snapshot(report)
    readings = meter(rows)
    periods = []
    for row in report["rate_periods"]:
        left, right = stamp(row["start"]), stamp(row["end"])
        if right < left or (periods and left != periods[-1][1]):
            raise ValueError("Invalid rate coverage.")
        periods.append((left, right, row["inr_per_kwh"], row["kg_per_kwh"]))
    if not periods or periods[-1][1] != stamp(report["through"]):
        raise ValueError("Incomplete rate history.")
    first, through = periods[0][0], periods[-1][1]
    if through - first > timedelta(days=32):
        raise ValueError("Invalid report length.")
    # Enumerate the report's completed quarter hours independently of the
    # application's action loop. A slot must fit fully inside a decision window.
    clock, rates = first, {}
    for left, right, tariff, emissions in periods:
        while clock + STEP <= right:
            rates[clock] = (tariff, emissions)
            clock += STEP
        if right != through and clock != right:
            raise ValueError("Rate change within a meter interval.")

    used, diffs, all_samples = set(), defaultdict(int), []
    missing = actions = 0
    for event in report["decisions"]:
        if event["state"] != "switched_off":
            continue
        actions += 1
        room = event["room"]
        start, stop = stamp(event["time"]), stamp(event["until"])
        if not event.get("baseline", {}).get("interval_end"):
            raise ValueError("Missing recorded baseline time.")
        before = stamp(event["baseline"]["interval_end"], quarter=True)
        if not start - timedelta(minutes=30) <= before <= start:
            raise ValueError("Baseline outside the decision window.")
        if (room, before) not in readings:
            raise ValueError("Reference meter lacks a decision baseline.")
        base = readings[room, before]
        if base != number(event["baseline"]["kw"]):
            diffs["baseline"] += 1

        samples, gaps = [], 0
        for instant, factors in rates.items():
            end = instant + STEP
            if instant < start or end > stop:
                continue
            key = room, end
            if key in used:
                raise ValueError("Overlapping decision windows.")
            used.add(key)
            if key not in readings:
                gaps += 1
                continue
            energy = (base - readings[key]) / 4
            amounts = [energy * number(x) if x is not None else None if energy else Decimal(0)
                       for x in factors]
            samples.append((energy, *amounts))
        if (event["intervals"], event["missing"], event["net"]) != (len(samples), gaps, totals(samples)):
            diffs["decision"] += 1
        all_samples.extend(samples)
        missing += gaps
    actual = dict(intervals=len(all_samples), missing=missing, net=totals(all_samples))
    if actual != report["follow_up"]:
        diffs["total"] += 1
    status = ("mismatch" if diffs else "no_evidence" if not all_samples else
              "incomplete" if missing or any(v is None for v in actual["net"].values()) else "matched")
    return dict(snapshot=digest, origin=report["origin"], status=status, switches=actions,
                reference=actual, differences=dict(diffs))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    parser.add_argument("reference_meter", type=Path)
    args = parser.parse_args()
    try:
        report = json.loads(args.snapshot.read_text(encoding="utf-8-sig"))
        with args.reference_meter.open(encoding="utf-8-sig", newline="") as f:
            result = reconcile(report, csv.DictReader(f))
    except (OSError, ValueError, TypeError, KeyError, AttributeError, InvalidOperation, csv.Error) as exc:
        parser.error(f"Cannot reconcile input. {exc}")
    print(json.dumps(result, indent=2))
    return 0 if result["status"] == "matched" else 1


if __name__ == "__main__":
    raise SystemExit(main())
