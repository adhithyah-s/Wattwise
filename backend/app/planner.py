"""Expected-cost planner: compare feasible operational actions over one shared horizon.

Each plan switches eligible equipment off at a different interval (now, after one interval,
or never). Plans are scored by expected cost, not just energy:

    expected cost = E[kWh] x tariff + P(someone returns after switch-off) x comfort penalty

Returns are modelled as a constant per-interval hazard derived from the room's observed history
(Laplace-smoothed, so it is never exactly zero). If someone returns before the switch-off, the
backend blocks the action and the equipment stays on. If they return after it, the equipment is
restarted (restart energy plus a comfort penalty) and stays on for the rest of the horizon.
The enumeration is exact, so the chosen plan is the true minimum of this objective.
"""
from . import config

PLANS = [("Shut down now", 0, "Switch off eligible equipment at this interval boundary."),
         ("Defer 15 min", 1, "Switch off at the next interval boundary if the room stays empty."),
         ("Keep running", None, "Original schedule. No change to equipment.")]


def selected_plan(plans):
    """Use the stored selection even if the list has been reordered for display."""
    selected = [plan for plan in plans if plan.get("selected")]
    if len(selected) == 1 and selected[0].get("feasible"):
        return selected[0]


def return_profile(p_return, n, early_share=None):
    """Probability that the first return happens in each interval. Constant hazard by default;
    `early_share` puts that share of the return probability in the first interval."""
    if n <= 0 or p_return <= 0:
        return [0.0] * max(n, 0)
    if early_share is not None and n > 1:
        rest = p_return * (1 - early_share) / (n - 1)
        return [p_return * early_share] + [rest] * (n - 1)
    hazard = 1 - (1 - p_return) ** (1 / n)
    return [hazard * (1 - hazard) ** j for j in range(n)]


def evaluate(total_kw, device_kw, intervals, switch_at, p_return, early_share=None):
    """Exact expected outcome of switching off at interval `switch_at` (None = never)."""
    n = intervals
    profile = return_profile(p_return, n, early_share)
    other_kwh = (total_kw - device_kw) * 0.25 * n
    if switch_at is None or switch_at >= n:
        return {"kwh": total_kw * 0.25 * n, "expected_kwh": total_kw * 0.25 * n, "p_disrupt": 0.0}
    # Deterministic case (nobody returns): device on until switch_at.
    nominal = other_kwh + device_kw * 0.25 * switch_at
    expected_device, p_disrupt, restart = 0.0, 0.0, 0.0
    for j, p_j in enumerate(profile):  # first return happens during interval j
        if j < switch_at:
            on = n  # occupied before switch-off: action blocked, device stays on
        else:
            on = switch_at + (n - j)
            p_disrupt += p_j
            restart += p_j * config.RESTART_KWH
        expected_device += p_j * on
    expected_device += (1 - sum(profile)) * switch_at
    return {"kwh": nominal, "expected_kwh": other_kwh + device_kw * 0.25 * expected_device + restart, "p_disrupt": p_disrupt}


def score(plan, tariff=None, penalty=None):
    tariff = config.TARIFF_INR_PER_KWH if tariff is None else tariff
    penalty = config.COMFORT_PENALTY_INR if penalty is None else penalty
    plan["expected_cost_inr"] = round(plan["expected_kwh"] * tariff + plan["p_disrupt"] * penalty, 2)
    return plan


def comfort_score(minutes):
    """Comfort-impact score per plan: expected minutes someone waits for switched-off equipment to restart."""
    return {"minutes": round(minutes, 2), "rating": "None" if minutes <= 0 else "Low" if minutes < 1 else
            "Moderate" if minutes < 3 else "High"}


def beta_quantile(successes, failures, q):
    """q-quantile of Beta(successes + 1, failures + 1), the posterior of a rate under a uniform prior."""
    import math
    a, b, n = successes + 1, failures + 1, 4000
    log_norm = math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b)
    total = 0.0
    for i in range(1, n):
        x = i / n
        total += math.exp(log_norm + (a - 1) * math.log(x) + (b - 1) * math.log(1 - x)) / n
        if total >= q:
            return x
    return 1.0


def saving_range(equipment, device, hours, history, action, level=0.9):
    """Range for one plan's saving: from the expected saving if the return risk is at the upper end of
    what the room's history supports (90% credible bound) up to the saving if nobody returns."""
    p_high = beta_quantile(history["returns"], history["days"] - history["returns"], level)
    stressed = next(p for p in compare(equipment, device, hours, p_high) if p["action"] == action)
    expected = next(p for p in compare(equipment, device, hours, history["p_return"]) if p["action"] == action)
    return {"low_kwh": round(min(stressed["expected_saving"], stressed["saving"]), 3), "expected_kwh": expected["expected_saving"],
            "high_kwh": stressed["saving"], "p_return_high": round(p_high, 3), "level": level,
            "low": config.impact(stressed["expected_saving"]), "high": config.impact(stressed["saving"]),
            "method": (f"Low end: expected saving if the return risk is {p_high:.0%}, the upper {level:.0%} bound supported by "
                       f"{history['returns']} returns on {history['days']} past days. High end: nobody returns.")}


def compare(equipment, device, hours, p_return=0.0, early_share=None, tariff=None, penalty=None):
    total_kw = sum(item["current_kw"] for item in equipment)
    n = round(hours / 0.25)
    original = total_kw * hours
    kept = [d["label"] for d in equipment if d["essential"]]
    plans = []
    for action, switch_at, note in PLANS:
        r = evaluate(total_kw, device["current_kw"], n, switch_at, p_return, early_share)
        saving = round(original - r["kwh"], 3)
        plans.append(score({
            "action": action, "kwh": round(r["kwh"], 3), "saving": saving, "hours": round(hours, 2), "feasible": True,
            "note": note, "expected_kwh": round(r["expected_kwh"], 3), "expected_saving": round(original - r["expected_kwh"], 3),
            "p_disrupt": round(r["p_disrupt"], 3), "expected_comfort_minutes": round(r["p_disrupt"] * config.RESTART_MINUTES, 2),
            "comfort_impact": comfort_score(r["p_disrupt"] * config.RESTART_MINUTES),
            "impact": config.impact(saving),
            "constraints": [f"Only {device['label']} switched; it is non-essential and permits shutdown",
                            "Protected and kept on: " + (", ".join(kept) or "none"),
                            "Room must remain unoccupied; any occupant blocks execution",
                            "Backend revalidates evidence freshness and expiry at approval"]}, tariff, penalty))
    # A delay that reaches the end of the horizon is equivalent to keeping the load on.
    plans.sort(key=lambda plan: (plan["expected_cost_inr"], plan["kwh"], plan["action"] != "Keep running"))
    best = plans[0]
    best["selected"] = True
    best["why"] = (f"Lowest expected cost among feasible plans over the same {hours:.2f} h horizon "
                   f"(₹{best['expected_cost_inr']:.2f}, including a {best['p_disrupt']:.1%} chance that someone returns "
                   f"to switched-off equipment, valued at ₹{config.COMFORT_PENALTY_INR if penalty is None else penalty:.0f} each). It touches only "
                   "non-essential equipment that permits shutdown in an unoccupied room.")
    return plans


def sensitivity(equipment, device, hours, observed_p):
    """Which plan wins as the return probability changes. Shows the choice is not predetermined."""
    rows = []
    cases = [("Observed history for this room", observed_p, None, "Spread evenly over the horizon"),
             ("Students often come back for forgotten items", 0.4, 0.8, "80% of returns in the first 15 min"),
             ("Evening study group usually arrives", 0.6, None, "Spread evenly over the horizon")]
    for label, p, early, shape in cases:
        plans = compare(equipment, device, hours, p, early)
        rows.append({"case": label, "p_return": round(p, 3), "timing": shape, "selected": plans[0]["action"],
                     "costs": {pl["action"]: pl["expected_cost_inr"] for pl in plans}})
    return rows


def assess(room, equipment, occupants, hours):
    """Plan comparison for a room without an actionable case, showing why each change is infeasible."""
    total_kw = sum(d["current_kw"] for d in equipment)
    keep = round(total_kw * hours, 3)
    plans = [{"action": "Keep running", "kwh": keep, "saving": 0, "feasible": True, "hours": hours,
              "note": "Original schedule.", "constraints": [], "impact": config.impact(0)}]
    for label, delay in (("Defer 15 min", 0.25), ("Shut down now", 0)):
        reasons = []
        candidates = [d for d in equipment if not d["essential"] and d["current_kw"] > 0]
        if occupants:
            reasons.append(f"Room occupied ({occupants} people, simulated): occupied-room services are preserved")
        protected = [d["label"] for d in equipment if d["essential"]]
        if not candidates:
            reasons.append("No non-essential load is running" + (f"; protected: {', '.join(protected)}" if protected else ""))
        elif not any("shutdown" in d["permitted"] for d in candidates):
            reasons.append("Running equipment is monitor-only (no shutdown permission configured)")
        saving = 0 if reasons else round(sum(d["current_kw"] for d in candidates if "shutdown" in d["permitted"])
                                         * max(0, hours - delay), 3)
        plans.append({"action": label, "kwh": round(keep - saving, 3), "saving": saving, "impact": config.impact(saving),
                      "hours": hours, "feasible": not reasons, "note": "", "constraints": reasons})
    return plans
