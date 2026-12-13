"""Build immutable-by-convention facts for reports, without calling a provider or issuing controls."""
import json
from collections import defaultdict
from datetime import datetime, time, timedelta, timezone
from decimal import Decimal
from hashlib import sha256

from fastapi import HTTPException

from . import accounts, config, forecast_jobs, live, planner, rates, simulator
from .account_model import STEP, MIN_ROWS, HORIZON
from .storage import transaction

UTC = timezone.utc
ZERO = Decimal(0)
METHOD = "impact-v3"


def number(value):
    return Decimal(str(value))


def period(start, end, zone, now):
    today = now.astimezone(zone).date()
    end = end or today
    if end.year < 1901 or end > today:
        raise HTTPException(422, "Choose an end date from 1901 through campus today.")
    start = start or end - timedelta(days=6)
    if not 0 <= (end - start).days < 31:
        raise HTTPException(422, "Choose 1 to 31 consecutive local dates.")
    left = datetime.combine(start, time.min, zone).astimezone(UTC)
    right = datetime.combine(end + timedelta(days=1), time.min, zone).astimezone(UTC)
    return start, end, left, right


def analyst_snapshot(owner, start=None, end=None, *, forecast=False):
    with transaction() as db:
        setup, revision, tables, signals, _, latest = accounts._campus_data(db, owner)
        actions = accounts.account_actions(db, owner)
        history = rates.read(db, owner)
        prediction = forecast_jobs.cached(db, owner) if forecast else None
        now = live.now()
    zone = accounts.campus_zone(setup["timezone"])
    mode = setup.get("occupancy_mode", "timetable")
    flags = accounts._current_flags(tables, latest, signals, zone, mode, revision, now)
    report = calculate(setup, revision, tables, actions, flags, now, start, end, rate_history=history)
    if forecast:
        prediction = prediction or forecast_jobs.calculate(owner, setup, revision, tables, now)
        if prediction:
            report["forecast"] = prediction
    return report


def demo_snapshot(db, run, start=None, end=None):
    now = datetime.fromisoformat(run["clock"])
    setup = dict(campus="WattWise demonstration", timezone="Asia/Kolkata",
                 tariff=config.TARIFF_INR_PER_KWH, emissions=config.EMISSION_KG_PER_KWH)
    _, _, left, right = period(start, end, accounts.campus_zone(setup["timezone"]), now)
    key = run["id"]
    readings = [dict(row) for row in db.execute(
        """SELECT room,time AS interval_end,kw,occupants FROM simulation_readings
           WHERE run=? AND time>? AND time<=? ORDER BY time DESC""",
        (key, left.astimezone(now.tzinfo).isoformat(), min(right, now).astimezone(now.tzinfo).isoformat()))]
    rooms = [dict(room=k, name=r["name"], type=r.get("type", ""), idle_kw=str(r["idle_kw"]))
             for k, r in simulator.ROOMS.items()]
    history = [dict(r) for r in db.execute(
        """SELECT r.id,r.room,r.status,r.plans,r.issued,r.horizon,e.time,e.outcome
           FROM recommendations r LEFT JOIN events e ON e.recommendation=r.id
           WHERE r.run=? ORDER BY r.issued DESC""", (key,))]
    saved = [dict(r) for r in db.execute("SELECT * FROM savings WHERE run=?", (key,))]
    return calculate(setup, 0, dict(rooms=rooms, readings=readings), history, [], now, start, end,
                     simulated=saved)


def calculate(setup, revision, tables, actions, flags, now, start=None, end=None, *, simulated=None, rate_history=None):
    demo = simulated is not None
    zone = accounts.campus_zone(setup["timezone"])
    mode = setup.get("occupancy_mode", "timetable")
    start, end, left, right = period(start, end, zone, now)
    until = min(now, right)
    expected = (until - left) // STEP
    ledger = rates.Ledger(setup, rate_history)
    factors, rate_periods = ledger.describe(left, until, zone, demo)
    rooms = {r["room"]: r for r in tables["rooms"]}
    items = tables.get("equipment", [])
    readings = [r for r in tables["readings"] if r.get("kw") not in (None, "")]
    series = defaultdict(dict)
    aligned = defaultdict(dict)
    for r in readings:
        t = datetime.fromisoformat(r["interval_end"]).astimezone(UTC)
        if t > now or r["room"] not in rooms:
            continue
        series[r["room"]][t] = r
        if left < t <= until:
            aligned[t][r["room"]] = number(r["kw"])
    issued = max((max(s) for s in series.values()), default=None)

    def proposed(kwh):
        total = rates.Totals()
        total.add(kwh, ledger.at(now))
        return total.display()

    def local(t):
        return t.astimezone(zone).isoformat()

    def coverage(n, total):
        return dict(intervals=n, expected=total, missing=total - n,
                    percent=round(n * 100 / total, 2) if total else None)

    slots, history, decisions = [], [], {}
    changes, gaps = defaultdict(list), defaultdict(int)
    budgets = {}
    if demo:
        for s in simulated:
            stamp = datetime.fromisoformat(s["time"])
            if left < stamp <= until:
                changes[s["recommendation"]].append((stamp, number(s["reference_kwh"]) - number(s["actual_kwh"])))
        for a in actions:
            t = datetime.fromisoformat(a["time"] or a["issued"])
            stop = datetime.fromisoformat(a["horizon"])
            if not left <= t < right and not (a["status"] == "executed" and t < left < stop):
                continue
            if a["status"] == "pending" and left <= now < right:
                plan = planner.selected_plan(json.loads(a["plans"]))
                if plan and stop > now:
                    budgets.setdefault(a["room"], number(plan["saving"]))
            if a["status"] == "executed":
                due = max(0, (min(until, stop) - max(left, t)) // STEP)
                gaps[a["id"]] = max(0, due - len(changes[a["id"]]))
            history.append((a, t, stop, a["outcome"] or a["status"]))
    else:
        measured = accounts.measure_actions(actions, readings, rooms, setup["tariff"], setup["emissions"],
                                            as_of=now, slots=slots) if actions else []
        decisions = {(a["room"], a["interval_end"]): a for a in reversed(measured)}
        for key, _, stamp, before, after in slots:
            if left < stamp <= until:
                if after is None:
                    gaps[key] += 1
                else:
                    changes[key].append((stamp, (number(before) - number(after)) / 4))
        for a in measured:
            t = datetime.fromisoformat(a["decided"])
            stop = datetime.fromisoformat(a["until"])
            if left <= t < right or (a["decision"] == "switched_off" and t < left < stop):
                history.append((a, t, stop, a["decision"]))
        # Current opportunity is one quarter-hour, capped by permitted running equipment.
        for f in flags:
            k = f["room"]
            t = datetime.fromisoformat(f["interval_end_utc"])
            if (not left <= now < right or not left < t <= now or (k, f["interval_end_utc"]) in decisions
                    or f["occupancy_source"] == "Timetable estimate" or not f["switch_off"]
                    or not any(s["room"] == k for s in tables.get("timetable", []))
                    or accounts._measurement_end(now, tables, k, zone) < now + STEP):
                continue
            cap = sum(number(e["kw"]) for e in f["switch_off"])
            excess = number(f["kw"]) - number(accounts.idle_kw(rooms[k], items))
            budgets[k] = min(cap, excess) / 4

    events = []
    net = rates.Totals()
    for a, t, stop, state in history:
        key = a["id"]
        action_total = ledger.total(changes[key])
        net.merge(action_total)
        events.append(dict(room=a["room"], time=local(t), state=state, until=local(stop),
                           closed=stop <= now or state in ("dismissed", "rejected", "blocked", "expired"),
                           intervals=len(changes[key]), missing=gaps[key],
                           net=action_total.display() if changes[key] else None))
        if not demo and state == "switched_off":
            # An independent meter export must confirm both the baseline and follow-up.
            events[-1]["baseline"] = dict(interval_end=a["interval_end"], kw=a["kw_before"])
    n = sum(e["intervals"] for e in events)

    unassessed = defaultdict(int)

    def demo_waste():
        for t, values in aligned.items():
            for k, kw in values.items():
                if series[k][t]["occupants"] is None:
                    unassessed[k] += 1
                    continue
                excess = kw - number(rooms[k]["idle_kw"])
                if (series[k][t]["occupants"] == 0 and excess > Decimal("0.15")
                        and not simulator.scheduled(simulator.ROOMS[k], (t - STEP).astimezone(zone))):
                    yield k, t, excess, True

    waste = demo_waste() if demo else accounts.waste_intervals(
        tables, zone, mode, decisions, left + STEP, until, unassessed=unassessed)
    evidence = defaultdict(list)
    idle = {k: number(accounts.idle_kw(r, items)) for k, r in rooms.items()}
    for k, t, _, counted in waste:
        evidence[k].append((t, aligned[t][k] - idle[k], counted))

    # A campus peak requires simultaneous observations from every configured room.
    complete = [(sum(v.values(), ZERO), t) for t, v in aligned.items() if len(v) == len(rooms)]
    peak = None
    if complete:
        kw, t = min(complete, key=lambda p: (-p[0], p[1]))
        peak = dict(kw=float(kw), start=local(t - STEP), end=local(t), complete_slots=len(complete),
                    ties=sum(v == kw for v, _ in complete),
                    contributors=[dict(room=k, kw=float(v)) for k, v in
                                  sorted(aligned[t].items(), key=lambda p: (-p[1], p[0]))])
    usage, avoidable, count = rates.Totals(), rates.Totals(), 0
    rows = []
    scheduled = {s["room"] for s in tables.get("timetable", [])}
    counted_rooms = {r["room"] for r in tables["readings"] if r.get("occupants") not in ("", None)}
    for k, room in rooms.items():
        data = series[k]
        vals = [(t, aligned[t][k] / 4) for t in data if left < t <= until]
        energy = ledger.total(vals)
        count += len(vals)
        usage.merge(energy)
        assessed = len(vals) - unassessed[k]
        ev = evidence[k]
        loss = ledger.total((t, v / 4) for t, v, _ in ev)
        avoidable.merge(loss)
        allowed = (any(not d["essential"] and "shutdown" in d["permitted"] for d in simulator.ROOMS[k]["equipment"])
                   if demo else bool(accounts.switchable(items, k)))
        ready = None
        if not demo:
            gap = next((i for i in range(MIN_ROWS) if not issued or issued - STEP * i not in data), MIN_ROWS)
            weekly = sum(issued - timedelta(days=7) + STEP * i in data for i in range(1, HORIZON + 1)) if issued else 0
            ready = dict(continuous=gap, first_gap=local(issued - STEP * gap) if issued and gap < MIN_ROWS else None,
                         weekly=weekly, has_schedule=k in scheduled, has_power=bool(data),
                         has_count=k in counted_rooms)
        rows.append(dict(room=k, name=room["name"], type=room["type"], idle_kw=float(idle[k]),
                         eligible=allowed, coverage=coverage(len(vals), expected), readiness=ready,
                         usage=energy.display() if vals else None, waste=loss.display() if assessed else None,
                         waste_coverage=coverage(assessed, len(vals)), hours=len(ev) / 4,
                         counted=sum(int(m) for _, _, m in ev), estimated=sum(int(not m) for _, _, m in ev),
                         last=local(max(t for t, _, _ in ev)) if ev else None,
                         opportunity=proposed(budgets[k]) if k in budgets else None, _rank=loss))
    # Compare like units. Fall back to energy if any applicable tariff is unknown.
    rank_unit = "inr" if avoidable.inr is not None else "kwh"
    rows.sort(key=lambda r: (-getattr(r["_rank"], rank_unit), -r["_rank"].kwh, r["room"]))
    for row in rows:
        row.pop("_rank")
    assessed = count - sum(unassessed.values())
    source = "Simulation" if demo else "Analyst"
    origins = sorted({row.get("source", "Fixture") for data in series.values()
                      for t, row in data.items() if left < t <= until})
    return dict(campus=setup["campus"], origin=source, sources=["Simulated"] if demo else origins,
                timezone=setup["timezone"], revision=revision,
                method=METHOD, start=str(start), end=str(end), through=local(until),
                partial=until < right, generated_at=live.now().isoformat(),
                factors=factors, rate_periods=rate_periods, ranking_unit=rank_unit,
                coverage=coverage(count, expected * len(rooms)), rooms=rows, peak=peak, decisions=events,
                usage=usage.display() if count else None, waste=avoidable.display() if assessed else None,
                waste_coverage=coverage(assessed, count),
                opportunity=proposed(sum(budgets.values(), ZERO)) if budgets else None,
                opportunity_basis="Selected pending plans" if demo else "Next 15 min at current load",
                follow_up=dict(intervals=n, missing=sum(e["missing"] for e in events),
                               net=net.display() if n else None),
                next_step=(f"Check {rows[0]['room']} against the schedule and verify occupancy before any action."
                           if avoidable.kwh else "Add the first power reading and people count." if not count
                           else "Check occupancy or schedule gaps before ruling out waste." if assessed < count
                           else "Check missing readings first." if count < expected * len(rooms)
                           else "Continue monitoring. No qualifying excess was found."))


def identify(report):
    report["snapshot"] = sha256(json.dumps(report, sort_keys=True, allow_nan=False).encode()).hexdigest()[:24]
    return report
