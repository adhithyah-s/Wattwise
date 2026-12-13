import json

from . import config, planner


def explain(rec):
    """Template explanation built only from recorded evidence and planner output (no LLM)."""
    data = dict(rec)
    data["evidence"] = proof = json.loads(data["evidence"])
    data["plans"] = plans = json.loads(data["plans"])
    best = planner.selected_plan(plans) or next(p for p in plans if p["action"] == "Keep running")
    data["selected_action"] = best["action"]
    data["estimated_kwh"] = best["saving"]
    last = proof["readings"][-1]
    data["explanation"] = (
        f"Scheduled use ended at {proof['session_end'][11:16]} IST. The two completed intervals since then were empty "
        f"(simulated occupancy 0) and metered {', '.join(f'{r['kw']:.1f}' for r in proof['readings'])} kW against an expected "
        f"idle load of {proof['idle_kw']:.1f} kW. Telemetry attributes the excess to non-essential equipment that permits "
        f"shutdown. '{best['action']}' uses {best['kwh']:.1f} kWh until {data['horizon'][11:16]} IST, an estimated "
        f"{best['saving']:.1f} kWh less than the original schedule. Latest reading: {last['time'][11:16]} IST.")
    device = next(d for d in proof["equipment"] if d["id"] == data["equipment"])
    history = proof.get("return_history", {"days": 0, "returns": 0, "p_return": 0.0})
    data["return_history"] = history
    data["sensitivity"] = planner.sensitivity(proof["equipment"], device, best["hours"], history["p_return"])
    data["saving_range"] = planner.saving_range(proof["equipment"], device, best["hours"], history, best["action"])
    data["impact"] = config.impact(best["saving"])
    data["factors"] = config.factors()
    data["reasoning"] = [
        {"step": "Schedule", "value": f"Session ended {proof['session_end'][11:16]} IST"},
        {"step": "Occupancy", "value": " / ".join(f"{r['time'][11:16]}: {r['occupants']} people" for r in proof["readings"])},
        {"step": "Meter", "value": " / ".join(f"{r['time'][11:16]}: {r['kw']:.2f} kW" for r in proof["readings"])},
        {"step": "Expected idle", "value": f"{proof['idle_kw']:.2f} kW (essential load)"},
        {"step": "Return risk", "value": f"{history['returns']} returns on {history['days']} past scheduled days "
                                         f"→ P(return) ≈ {history['p_return']:.1%} (Laplace-smoothed)"},
        {"step": "Calculation", "value": f"{best['saving']:.2f} kWh = eligible kW × hours switched off; "
                                         f"≈ ₹{best['saving'] * config.TARIFF_INR_PER_KWH:.2f}, "
                                         f"{best['saving'] * config.EMISSION_KG_PER_KWH:.2f} kg CO₂"},
        {"step": "Decision rule", "value": f"Minimum expected cost: energy at ₹{config.TARIFF_INR_PER_KWH:.2f}/kWh "
                                           f"+ ₹{config.COMFORT_PENALTY_INR:.0f} per return to switched-off equipment"},
    ]
    return data
