"""Time-of-day tariff and grid-carbon profile (assumptions, configurable).

Tariff: the flat energy charge (config.TARIFF_INR_PER_KWH) with a KERC-style time-of-day adjustment for HT
consumers: +Rs 1.00/kWh in the morning and evening peaks (06:00-10:00, 18:00-22:00) and -Rs 1.00/kWh at night
(22:00-06:00). Check the campus's tariff order before quoting.
Carbon: the CEA weighted average (config.EMISSION_KG_PER_KWH) shaped by hour. Midday solar lowers grid intensity
and the evening ramp after sunset raises it. The shape is an illustrative assumption: the daily mean stays close
to the CEA average, so flat-rate totals elsewhere in the app remain comparable.
"""
import os

from .config import EMISSION_KG_PER_KWH, TARIFF_INR_PER_KWH

PEAK_ADD = float(os.getenv("WATTWISE_TOD_PEAK_INR", 1.0))
NIGHT_REBATE = float(os.getenv("WATTWISE_TOD_NIGHT_INR", 1.0))
PEAKS = ((6, 10), (18, 22))
# Relative carbon intensity by hour (mean ~1.0).
SHAPE = [1.02] * 6 + [1.0] * 4 + [0.86] * 6 + [1.0] * 2 + [1.14] * 4 + [1.06] * 2


def band(t):
    h = t.hour
    if any(a <= h < b for a, b in PEAKS):
        return "peak"
    if h >= 22 or h < 6:
        return "off-peak"
    return "normal"


def price(t):
    b = band(t)
    return TARIFF_INR_PER_KWH + (PEAK_ADD if b == "peak" else -NIGHT_REBATE if b == "off-peak" else 0.0)


def carbon(t):
    return EMISSION_KG_PER_KWH * SHAPE[t.hour]


def profile():
    from datetime import datetime
    rows = []
    for h in range(24):
        t = datetime(2026, 1, 1, h)
        rows.append({"hour": h, "band": band(t), "inr_per_kwh": round(price(t), 2), "kg_per_kwh": round(carbon(t), 3)})
    return {"hours": rows, "flat_inr_per_kwh": TARIFF_INR_PER_KWH, "flat_kg_per_kwh": EMISSION_KG_PER_KWH,
            "mean_kg_per_kwh": round(sum(r["kg_per_kwh"] for r in rows) / 24, 3),
            "source": "Assumption: KERC-style time-of-day adjustment (+Rs 1 peak 06-10 and 18-22, -Rs 1 night 22-06) "
                      "and an illustrative hourly carbon shape around the CEA 2023-24 average. Configurable."}


def interval_value(kwh_by_time):
    """Cost and carbon of energy spread over specific intervals: [(datetime, kwh), ...]."""
    inr = sum(k * price(t) for t, k in kwh_by_time)
    co2 = sum(k * carbon(t) for t, k in kwh_by_time)
    return {"inr": round(inr, 2), "co2_kg": round(co2, 3)}
