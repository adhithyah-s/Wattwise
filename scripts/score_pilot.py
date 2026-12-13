"""Offline paired-room pilot review. Never certify savings from a change in load alone."""
import argparse
from collections import Counter
import csv
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import json
from pathlib import Path

from scripts.reconcile_follow_up import STEP, meter, reconcile, stamp


def _round(x):
    return float(x.quantize(Decimal(".01"), rounding=ROUND_HALF_UP))


def review(report, readings, pairs):
    readings = list(readings)
    check = reconcile(report, readings)
    if check["status"] in ("mismatch", "no_evidence"):
        return dict(status=check["status"], reconciliation=check, verified=False)
    values = meter(readings)
    evidence = {}
    for r in readings:
        key = r["room"].strip(), stamp(r["interval_end"], quarter=True)
        evidence[key] = (r.get("occupants"), r.get("scheduled"), r.get("intervention"))
    choices = {}
    for row in pairs:
        key = row["room"].strip(), stamp(row["decision_time"])
        if key in choices or not row["control"].strip() or row["control"].strip() == key[0]:
            raise ValueError("Each action needs one distinct comparison room.")
        choices[key] = row["control"].strip()
    pilot = report.get("pilot")
    if pilot:
        if pilot["status"] != "review_required" or not pilot.get("adjusted"):
            return dict(status="incomplete", verified=False, reconciliation=check, adjusted_kwh=None)
        if any(room != pilot["room"] or c != pilot["control"] for (room, _), c in choices.items()):
            raise ValueError("The comparison rooms differ from the pilot snapshot.")
        recorded = {stamp(e["time"]): e for e in pilot["events"]}
    decisions = [r for r in report["decisions"] if r["state"] == "switched_off"]
    expected = {(r["room"], stamp(r["time"])) for r in decisions}
    if set(choices) != expected or len(expected) != len(decisions):
        raise ValueError("Match every recorded switch by room and decision time.")
    # Avoid comparing two interventions, even when one of them is in a different window.
    if set(choices.values()) & {r["room"] for r in decisions}:
        raise ValueError("An intervention room cannot be used as an untreated comparison.")
    left = stamp(report["rate_periods"][0]["start"])
    through = stamp(report["through"])
    consumed, excluded, details = set(), Counter(), []
    adjusted = Decimal(0)
    for event in decisions:
        room, start = event["room"], stamp(event["time"])
        control = choices[room, start]
        stop = stamp(event["until"])
        baseline = stamp(event["baseline"]["interval_end"], quarter=True)
        if not event["closed"] or start < left or stop > through or stop <= start:
            excluded["window_not_complete"] += 1
            continue
        if any(evidence.get((k, baseline)) != ("0", "0", "0") for k in (room, control)):
            excluded["baseline_evidence"] += 1
            continue
        first = baseline
        while first < start:
            first += STEP
        slots = [first + STEP*i for i in range(1, (stop - first) // STEP + 1)]
        if not slots or len(slots) != event["intervals"] or event["missing"]:
            excluded["incomplete_follow_up"] += 1
            continue
        if any(evidence.get((room, t)) != ("0", "0", "1") or
               evidence.get((control, t)) != ("0", "0", "0") for t in slots):
            excluded["occupancy_schedule_or_operator_evidence"] += 1
            continue
        if pilot:
            record = recorded[start]
            supplied = [(stamp(row["end"]), Decimal(str(row["room_kw"])), Decimal(str(row["control_kw"])))
                        for row in record["intervals"]]
            expected_values = [(t, values[room, t], values[control, t]) for t in slots]
            if supplied != expected_values or Decimal(str(record["control_baseline_kw"])) != values[control, baseline]:
                return dict(status="mismatch", verified=False, reconciliation=check, adjusted_kwh=None,
                            reason="Independent meter intervals differ from the pilot snapshot.")
        if any((control, t) in consumed for t in slots):
            raise ValueError("A comparison interval was reused across decisions.")
        consumed.update((control, t) for t in slots)
        def change(k):
            return sum((values[k, baseline] - values[k, t]) / 4 for t in slots)
        raw, trend = change(room), change(control)
        adjusted += raw - trend
        details.append(dict(room=room, control=control, decision_time=event["time"], intervals=len(slots),
                            raw_kwh=_round(raw), control_change_kwh=_round(trend),
                            adjusted_kwh=_round(raw - trend)))
    complete = not excluded and check["status"] == "matched" and bool(details)
    if pilot and complete and _round(adjusted) != pilot["adjusted"]["kwh"]:
        return dict(status="mismatch", verified=False, reconciliation=check, adjusted_kwh=None,
                    reason="Adjusted energy differs from the pilot snapshot.")
    return dict(status="review_required" if complete else "incomplete", verified=False,
                reconciliation=check, excluded=dict(excluded), pairs=details,
                adjusted_kwh=_round(adjusted) if complete else None,
                method="Paired change from pre-action kW. Review baseline comparability and parallel trends.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("snapshot", "meter", "pairs"):
        parser.add_argument(key, type=Path)
    args = parser.parse_args()
    try:
        with args.meter.open(encoding="utf-8-sig", newline="") as m, args.pairs.open(
                encoding="utf-8-sig", newline="") as p:
            result = review(json.loads(args.snapshot.read_text(encoding="utf-8-sig")),
                            csv.DictReader(m), csv.DictReader(p))
    except (OSError, ValueError, TypeError, KeyError, InvalidOperation, csv.Error) as exc:
        parser.error(f"Cannot assess pilot. {exc}")
    print(json.dumps(result, indent=2))
    return 0 if result["status"] == "review_required" else 1


if __name__ == "__main__":
    raise SystemExit(main())
