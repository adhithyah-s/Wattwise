"""Read-only question layer over numbers WattWise has already computed.

This is not a language model. Each supported question is a fixed pattern mapped to a database query, and every
answer quotes the stored numbers it used. An unsupported question gets the list of supported ones. Nothing here
can approve, change or create anything.
"""
import re

QUESTIONS = [
    "Which room wasted the most this week?",
    "What causes the most waste?",
    "How much have we saved?",
    "What is pending approval?",
    "Why was Computer Lab A flagged?",
    "How accurate is the forecast?",
    "When is the next peak?",
    "What does the real meter show?",
]


def normalise(q):
    return re.sub(r"[^a-z0-9 ]", " ", q.lower()).split()


def answer(question, ctx):
    """ctx: lazily evaluated callables, so only the data a question needs is computed."""
    words = set(normalise(question))
    text = " ".join(normalise(question))
    if not words:
        return _unknown()
    if "real" in words or "unicon" in words or "trobe" in text:
        v = ctx["real"]()
        if not v.get("available"):
            return _ans("The real meter has no readings for this simulation date.", ["real-meter"])
        ev = v.get("evaluation") or {}
        return _ans(f"The real La Trobe meter reads {v['latest']['kw']:.1f} kW now (learned after-hours base load "
                    f"{v['base_load_kw']} kW). On its held-out week the forecast error is {ev.get('model_mae_kw')} kW against "
                    f"{ev.get('baseline_mae_kw')} kW for same-time-last-week. {v['flag']['intervals_today']} after-hours intervals "
                    f"today were above the base load.", ["real-meter"])
    if "why" in words and ("flagged" in words or "flag" in words):
        overview = ctx["overview"]()
        for r in overview["rooms"]:
            if all(w in words for w in normalise(r["name"]) if len(w) > 1) or r["id"] in text.replace(" ", "-"):
                f = r.get("flag")
                if not f:
                    return _ans(f"{r['name']} has no waste flag at {overview['clock'][11:16]} IST. Status: {r['status']}.", ["overview"])
                e = f["evidence"]
                return _ans(f"{r['name']} is flagged ({f['status']}): {e['occupancy']} people, meter {e['meter_kw']} kW against an "
                            f"expected idle {e['expected_idle_kw']} kW, scheduled use: {', '.join(e['scheduled_use']) or 'none'}.", ["overview"])
        return _ans("Name a room, for example: Why was Computer Lab A flagged?", [])
    if ("cause" in words or "causes" in words) and "waste" in text:
        w = ctx["insights"]()["waste"]
        top = sorted(w["totals"].items(), key=lambda kv: -kv[1]["kwh"])
        return _ans("Waste in the last 7 days by cause: " + "; ".join(
            f"{w['labels'][k]} {v['kwh']:.1f} kWh ({v['share'] * 100:.0f}%)" for k, v in top) + ".", ["insights"])
    if ("waste" in words or "wasted" in words or "wasting" in words) and ("room" in words or "most" in words or "which" in words):
        w = ctx["insights"]()["waste"]
        r = w["rooms"][0]
        return _ans(f"{r['name']} wasted the most in the last 7 days: {r['kwh']:.1f} kWh (₹{r['impact']['inr']:.0f}) above idle "
                    f"with nobody in the room.", ["insights"])
    if words & {"saved", "save", "saving", "savings"}:
        o = ctx["overview"]()
        return _ans(f"Measured savings so far: {o['saved_kwh']:.1f} kWh (₹{o['saved']['inr']:.2f}). Approved but not yet measured "
                    f"(estimate): {o['estimated_kwh']:.1f} kWh. Each measured kWh is traced to an action and a meter interval.", ["overview", "actions"])
    if words & {"pending", "approval", "approve", "waiting"}:
        p = ctx["optimization"]()["pending"]
        if not p:
            return _ans("Nothing is awaiting approval right now.", ["optimization"])
        return _ans(f"{len(p)} recommendation(s) await approval: " + "; ".join(
            f"{x.get('room_name', x.get('room'))}: {x.get('selected_action', '')} (est. {x.get('estimated_kwh', 0):.1f} kWh)" for x in p) + ".", ["optimization"])
    if words & {"accurate", "accuracy", "error", "mae"}:
        ev = ctx["evaluation"]()
        c = (ev.get("ablation") or {}).get("campus") or {}
        m, b = (c.get("with_schedule") or {}).get("mae_kw"), (c.get("baseline") or {}).get("mae_kw")
        sim = (f"On the held-out simulated week the campus forecast error is {m:.2f} kW against {b:.2f} kW for "
               f"same-time-last-week. " if m and b else "")
        return _ans(sim + "On real public data (UNICON, one La Trobe meter, 188 days) the error was 19.6% lower than that "
                    "baseline.", ["forecasting", "docs/evaluation/unicon"])
    if "peak" in words:
        p = ctx["peak"]()
        return _ans(f"The next-24-hour campus peak is forecast at {p['peak_kw']} kW ({p['peak_kva']} kVA) at "
                    f"{p['peak_time'][11:16]} IST. {p['finding']}", ["forecasting"])
    return _unknown()


def _ans(text, sources):
    return {"answer": text, "sources": sources, "supported": True,
            "note": "Answered from stored WattWise numbers with a fixed query. No language model is used."}


def _unknown():
    return {"answer": "I can answer only these questions from stored numbers.", "sources": [], "supported": False,
            "suggestions": QUESTIONS, "note": "No language model is used, so unsupported questions are not guessed."}
