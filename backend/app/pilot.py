"""Analyst-only comparison of two rooms using recorded decisions and device readings."""
from datetime import datetime, timedelta
from decimal import Decimal

from fastapi import HTTPException

from . import accounts, impact, live, rates
from .storage import transaction

STEP = timedelta(minutes=15)


def report(owner, room, control, start=None, end=None):
    with transaction() as db:
        setup, revision, tables, *_ = accounts._campus_data(db, owner, include_sources=True)
        actions = accounts.account_actions(db, owner)
        history = rates.read(db, owner)
        now = live.now()
    return compare(setup, revision, tables, actions, history, now, room, control, start, end)


def compare(setup, revision, tables, actions, history, now, room, control, start=None, end=None):
    pair = {room, control}
    if len(pair) != 2 or not pair.issubset({r["room"] for r in tables["rooms"]}):
        raise HTTPException(422, "Choose two different rooms in your campus.")
    zone = accounts.campus_zone(setup["timezone"])
    _, _, left, _ = impact.period(start, end, zone, now)
    # Keep the download compatible with the independent meter reconciliation tool.
    subset = {**tables, **{k: [r for r in tables.get(k, []) if r["room"] in pair]
                            for k in ("rooms", "readings", "equipment", "timetable")}}
    snapshot = impact.calculate(setup, revision, subset, [a for a in actions if a["room"] == room],
                                [], now, start, end, rate_history=history)
    through = datetime.fromisoformat(snapshot["through"])
    ledger = rates.Ledger(setup, history)
    samples = {(r["room"], datetime.fromisoformat(r["interval_end"])): r for r in subset["readings"]}
    schedules = {r["room"] for r in subset["timetable"]}
    other_actions = [(datetime.fromisoformat(a["decided"]), datetime.fromisoformat(a["until"]))
                     for a in actions if a["room"] == control and a["decision"] == "switched_off"]
    counts = {key: 0 for key in pair}

    def from_device(r):
        return (r.get("kw_source") == r.get("occupants_source") == "Device"
                and r.get("kw") not in (None, "") and r.get("occupants") not in (None, ""))

    for (key, t), r in samples.items():
        if left < t <= through and from_device(r):
            counts[key] += 1

    def scheduled(key, t):
        local = (t - STEP).astimezone(zone)
        return ((not accounts.closed_day(subset, local.date()) and accounts.in_class(subset, key, local))
                or accounts._measurement_end(t - STEP, subset, key, zone) < t)

    def evaluate(event):
        decided, stop = map(datetime.fromisoformat, (event["time"], event["until"]))
        if not event["closed"] or decided < left or stop > through:
            return "Include the entire completed switch-off window in the date range."
        if not pair.issubset(schedules):
            return "Add a timetable for each room so that class periods can be excluded."
        if not event["baseline"]["interval_end"]:
            return "The baseline reading is missing."
        base = datetime.fromisoformat(event["baseline"]["interval_end"])
        if not decided - accounts.FRESH <= base <= decided or base.minute % 15 or base.second or base.microsecond:
            return "The baseline is stale or off the meter grid."
        if any(a < stop and b > base - STEP for a, b in other_actions):
            return "A switch-off in the comparison room overlaps this window."
        boundary = base
        while boundary < decided:
            boundary += STEP
        ends = [boundary + STEP * i for i in range(1, (stop - boundary) // STEP + 1)]
        if not ends or len(ends) != event["intervals"] or event["missing"]:
            return "The switch-off has no complete follow-up or has missing readings."
        for t in [base, *ends]:
            for key in (room, control):
                reading = samples.get((key, t), {})
                if not from_device(reading):
                    return f"{key} needs device power and occupancy at {t.astimezone(zone).isoformat()}."
                if int(reading["occupants"]) or scheduled(key, t):
                    return f"{key} was occupied or scheduled during the comparison."
        def power(key, t):
            return Decimal(str(samples[key, t]["kw"]))
        if power(room, base) != Decimal(str(event["baseline"]["kw"])):
            return "The baseline has changed since the decision."
        # Positive means demand fell more in the intervention room. Preserve rebounds.
        changes = []
        evidence = []
        for t in ends:
            raw = (power(room, base) - power(room, t)) / 4
            trend = (power(control, base) - power(control, t)) / 4
            changes.append((t, raw - trend))
            evidence.append(dict(end=t.astimezone(zone).isoformat(), room_kw=float(power(room, t)),
                                 control_kw=float(power(control, t)), adjusted_kwh=float(raw - trend)))
        return changes, evidence, float(power(control, base))

    results, total = [], []
    for event in snapshot["decisions"]:
        if event["state"] != "switched_off":
            continue
        check = evaluate(event)
        row = dict(time=event["time"], baseline=event["baseline"])
        if isinstance(check, str):
            row["excluded"] = check
        else:
            changes, evidence, baseline = check
            total.extend(changes)
            row.update(control_baseline_kw=baseline, intervals=evidence, adjusted=ledger.total(changes).display())
        results.append(row)

    complete = bool(results) and all("excluded" not in item for item in results)
    snapshot["pilot"] = dict(room=room, control=control, paired_device_intervals=counts, events=results,
                             adjusted=ledger.total(total).display() if complete else None,
                             status="review_required" if complete else "incomplete" if results else "no_actions",
                             verified=False, method="Paired pre-action change over complete 15-minute intervals. "
                             "Check meter identity, parallel trends and independent operator records before claiming savings.")
    return impact.identify(snapshot)
