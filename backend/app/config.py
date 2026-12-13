"""Configurable assumptions. Every value can be overridden with an environment variable.

Defaults and their sources:
- Tariff: Rs 7.20/kWh, KERC FY 2025-26 HT-2(c)(ii) energy charge for private educational
  institutions (as reproduced in a secondary tariff summary). Fixed/demand charges are excluded.
  Verify against the current KERC tariff order before quoting.
- Grid emission factor: 0.727 kg CO2/kWh, CEA CO2 Baseline Database v20.0 (Dec 2024),
  weighted average for 2023-24.
- Comfort and restart penalties are planning assumptions, not measured values.
"""
import os


def _f(name, default):
    return float(os.getenv(name, default))


TARIFF_INR_PER_KWH = _f("WATTWISE_TARIFF_INR_PER_KWH", 7.20)
EMISSION_KG_PER_KWH = _f("WATTWISE_EMISSION_KG_PER_KWH", 0.727)
# Cost charged to a plan each time someone returns to equipment that was switched off
# (waiting for restart, lost work). Expressed in rupees so it can be traded off against energy.
COMFORT_PENALTY_INR = _f("WATTWISE_COMFORT_PENALTY_INR", 50.0)
RESTART_MINUTES = _f("WATTWISE_RESTART_MINUTES", 5.0)
RESTART_KWH = _f("WATTWISE_RESTART_KWH", 0.05)
# Campus extrapolation: how many rooms on campus resemble each monitored room type (assumption).
CAMPUS_SIMILAR_LABS = _f("WATTWISE_CAMPUS_SIMILAR_LABS", 40)
CAMPUS_SIMILAR_CLASSROOMS = _f("WATTWISE_CAMPUS_SIMILAR_CLASSROOMS", 150)

# Business case (assumptions, configurable). Per-room kit: an ESP32 with a CT clamp and an occupancy counter,
# plus installation. Demand charge and power factor are placeholders: replace them with the campus's HT tariff values.
KIT_COST_INR_PER_ROOM = _f("WATTWISE_KIT_COST_INR_PER_ROOM", 6000)
DEMAND_CHARGE_INR_PER_KVA_MONTH = _f("WATTWISE_DEMAND_CHARGE_INR_PER_KVA_MONTH", 350)
POWER_FACTOR = _f("WATTWISE_POWER_FACTOR", 0.9)

SOURCES = {
    "tariff": "KERC FY 2025-26 HT-2(c)(ii) private educational institutions energy charge, ₹7.20/kWh (assumed; configurable)",
    "emission": "CEA CO2 Baseline Database v20.0, 2023-24 weighted average 0.727 tCO2/MWh (configurable)",
    "comfort": "Planning assumption: ₹50 per return to switched-off equipment, 5 min restart (configurable)",
    "kit": "Planning assumption: ₹6,000 per monitored room for an ESP32 meter with CT clamp, occupancy counter and installation (configurable)",
    "demand": "Placeholder: ₹350 per kVA per month maximum-demand charge at power factor 0.9. Replace with the campus's HT tariff (configurable)",
}


def impact(kwh):
    """Convert energy to cost and emissions with the configured factors."""
    if kwh is None:
        return {"kwh": None, "inr": None, "co2_kg": None}
    return {"kwh": round(kwh, 3), "inr": round(kwh * TARIFF_INR_PER_KWH, 2), "co2_kg": round(kwh * EMISSION_KG_PER_KWH, 3)}


def factors():
    return {"tariff_inr_per_kwh": TARIFF_INR_PER_KWH, "emission_kg_per_kwh": EMISSION_KG_PER_KWH,
            "comfort_penalty_inr": COMFORT_PENALTY_INR, "restart_minutes": RESTART_MINUTES,
            "restart_kwh": RESTART_KWH, "kit_cost_inr_per_room": KIT_COST_INR_PER_ROOM,
            "demand_charge_inr_per_kva_month": DEMAND_CHARGE_INR_PER_KVA_MONTH, "power_factor": POWER_FACTOR,
            "sources": SOURCES}
