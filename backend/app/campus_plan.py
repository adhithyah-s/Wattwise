"""Campus-wide switch-off schedule, solved as a small constraint program with OR-Tools CP-SAT.

For every room whose scheduled use has ended today, choose one 15-minute boundary at which to switch its
non-essential, shutdown-permitted equipment off (or keep it running to the end of the room's day).

  minimise   sum over rooms of  energy cost while on (time-of-day tariff) + P(someone returns after the
             switch-off) x comfort penalty
  subject to each room gets exactly one choice;
             at most `staff` switch-offs per 15-minute slot (one facilities walk-round can only reach so many rooms);
             occupied rooms, essential equipment and equipment without shutdown permission are excluded;
             nothing is switched before the room's last class has ended.

If OR-Tools is not installed (for example on the hosted build), an exact-for-one-room greedy fallback is used
and labelled as such. Nothing here changes equipment: each row still needs admin approval."""
from datetime import timedelta

from . import config
from .detection import return_history
from .simulator import ROOMS, STEP, at_minute, sessions, state


def _hazard(p_return, n):
    return 1 - (1 - p_return) ** (1 / n) if n > 0 and p_return > 0 else 0.0


def candidates(db, run, now, tariff, penalty, tod_surcharge):
    rooms, excluded = [], []
    for key, room in ROOMS.items():
        spans = sessions(key, now.date())
        occupants, equipment = state(db, run, key, now)
        eligible = [d for d in equipment if not d["essential"] and "shutdown" in d["permitted"] and d["current_kw"] > 0]
        if all(d["essential"] for d in room["equipment"]):
            excluded.append({"room": key, "name": room["name"], "reason": "Exclusion list: essential equipment only"})
            continue
        if not spans:
            excluded.append({"room": key, "name": room["name"], "reason": "No scheduled use today"})
            continue
        end = at_minute(now, spans[-1][1])
        day_end = at_minute(now, room["base_end"]) if room["base_end"] else end + timedelta(minutes=90)
        start = max(end, now)
        if start >= day_end:
            excluded.append({"room": key, "name": room["name"], "reason": "Room's day has already ended"})
            continue
        if now < end:
            excluded.append({"room": key, "name": room["name"], "reason": f"Class in progress until {end.strftime('%H:%M')} IST"})
            continue
        if occupants:
            excluded.append({"room": key, "name": room["name"], "reason": f"Occupied ({occupants} people, simulated)"})
            continue
        if not eligible:
            excluded.append({"room": key, "name": room["name"], "reason": "Nothing switchable is running (monitor-only or already off)"})
            continue
        kw = sum(d["current_kw"] for d in eligible)
        n = round((day_end - start) / STEP)
        history = return_history(db, run, key, now)
        h = _hazard(history["p_return"], n)
        slots = [start + STEP * i for i in range(n)]
        price = [tariff * (1 + tod_surcharge if 18 <= t.hour < 22 else 1) for t in slots]
        options = []
        for k in range(n + 1):  # k = number of slots left on before switching off; k = n means keep running
            energy = sum(kw * 0.25 * price[i] for i in range(k))
            p_disrupt = 0.0 if k == n else (1 - h) ** k * (1 - (1 - h) ** (n - k))
            options.append({"k": k, "time": slots[k].isoformat() if k < n else None,
                            "kwh_on": round(kw * 0.25 * k, 3), "cost": energy + p_disrupt * penalty, "p_disrupt": p_disrupt})
        rooms.append({"room": key, "name": room["name"], "kw": round(kw, 2), "equipment": [d["label"] for d in eligible],
                      "kept_on": [d["label"] for d in equipment if d["essential"]], "start": start.isoformat(),
                      "day_end": day_end.isoformat(), "slots": [s.isoformat() for s in slots], "n": n,
                      "p_return": history["p_return"], "options": options,
                      "keep_kwh": round(kw * 0.25 * n, 3), "keep_cost": options[-1]["cost"]})
    return rooms, excluded


def solve(rooms, staff):
    """Pick one option per room minimising total expected cost with at most `staff` switch-offs per slot."""
    try:
        from ortools.sat.python import cp_model
    except ImportError:
        return _greedy(rooms, staff), "Greedy fallback (OR-Tools not installed)"
    m = cp_model.CpModel()
    scale = 100  # costs in paise, CP-SAT needs integers
    x = {}
    for r in rooms:
        for o in r["options"]:
            x[r["room"], o["k"]] = m.NewBoolVar(f"{r['room']}_{o['k']}")
        m.AddExactlyOne(x[r["room"], o["k"]] for o in r["options"])
    times = sorted({o["time"] for r in rooms for o in r["options"] if o["time"]})
    for t in times:
        m.Add(sum(x[r["room"], o["k"]] for r in rooms for o in r["options"] if o["time"] == t) <= staff)
    m.Minimize(sum(round(o["cost"] * scale) * x[r["room"], o["k"]] for r in rooms for o in r["options"]))
    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = 5
    status = solver.Solve(m)
    if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        return _greedy(rooms, staff), "Greedy fallback (solver found no solution)"
    choice = {r["room"]: next(o["k"] for o in r["options"] if solver.Value(x[r["room"], o["k"]])) for r in rooms}
    return choice, "OR-Tools CP-SAT, optimal" if status == cp_model.OPTIMAL else "OR-Tools CP-SAT, feasible"


def _greedy(rooms, staff):
    used, choice = {}, {}
    for r in sorted(rooms, key=lambda r: -r["kw"]):
        for o in sorted(r["options"], key=lambda o: o["cost"]):
            if o["time"] is None or used.get(o["time"], 0) < staff:
                choice[r["room"]] = o["k"]
                if o["time"]:
                    used[o["time"]] = used.get(o["time"], 0) + 1
                break
    return choice


def plan(db, run, now, staff=1, tariff=None, penalty=None, tod_surcharge=0.0):
    tariff = config.TARIFF_INR_PER_KWH if tariff is None else tariff
    penalty = config.COMFORT_PENALTY_INR if penalty is None else penalty
    rooms, excluded = candidates(db, run, now, tariff, penalty, tod_surcharge)
    choice, solver = solve(rooms, staff) if rooms else ({}, "Nothing to schedule")
    rows, total_saving, total_cost, keep_cost = [], 0.0, 0.0, 0.0
    for r in rooms:
        o = r["options"][choice[r["room"]]]
        saving = round(r["keep_kwh"] - o["kwh_on"], 3)
        total_saving += saving
        total_cost += o["cost"]
        keep_cost += r["keep_cost"]
        rows.append({"room": r["room"], "name": r["name"], "equipment": r["equipment"], "kept_on": r["kept_on"], "kw": r["kw"],
                     "switch_off": o["time"], "day_end": r["day_end"], "saving_kwh": saving, "impact": {**config.impact(saving), "inr": round(saving * tariff, 2)},
                     "p_return": round(r["p_return"], 3), "p_disrupt": round(o["p_disrupt"], 3),
                     "comfort_minutes": round(o["p_disrupt"] * config.RESTART_MINUTES, 2),
                     "expected_cost_inr": round(o["cost"], 2), "keep_cost_inr": round(r["keep_cost"], 2)})
    rows.sort(key=lambda r: (r["switch_off"] or "9"))
    per_slot = {}
    for r in rows:
        if r["switch_off"]:
            per_slot[r["switch_off"]] = per_slot.get(r["switch_off"], 0) + 1
    return {"clock": now.isoformat(), "solver": solver, "rows": rows, "excluded": excluded,
            "totals": {"saving_kwh": round(total_saving, 3), "saving": {**config.impact(total_saving), "inr": round(total_saving * tariff, 2)},
                       "expected_cost_inr": round(total_cost, 2), "keep_cost_inr": round(keep_cost, 2)},
            "constraints": {"staff_per_slot": staff, "max_used_per_slot": max(per_slot.values(), default=0),
                            "tod_surcharge": tod_surcharge, "tariff": tariff, "penalty": penalty},
            "formulation": ("Minimise Σ rooms [energy cost while on, with an optional 18:00–22:00 time-of-day surcharge, "
                            "+ P(return after switch-off) × comfort penalty], one choice per room, at most "
                            f"{staff} switch-off(s) per 15-minute slot, exclusion list and occupied rooms never switched."),
            "note": "A schedule to review, not an action: each switch-off still needs admin approval. Readings are simulated."}
