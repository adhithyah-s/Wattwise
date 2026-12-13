"""Small allowlist of read-only questions. No SQL, tools, or generated answers."""
from datetime import datetime, time, timedelta, timezone
import re

from .accounts import campus_zone
from .impact_views import metric, num


def answer(r, question):
    q = " ".join(question.casefold().replace("’", "'").strip(" ?.\n").split())
    q = {"what was the peak demand": "what was peak demand",
         "what was our energy consumption": "show consumption",
         "how much electricity did we use": "show consumption",
         "what did we spend on electricity": "show energy cost",
         "when is the forecast peak": "show forecast peak",
         "how much energy did we save this period": "show signed savings"}.get(q, q)

    def reply(intent, text, **facts):
        return dict(intent=intent, answer=text, snapshot=r["snapshot"], origin=r["origin"],
                    start=r["start"], end=r["end"], timezone=r["timezone"], facts=facts)

    def find(key):
        matches = [x for x in r["rooms"] if x["room"].casefold() == key]
        return matches[0] if len(matches) == 1 else None

    def unclear():
        return reply("clarify", "Specify a supported measure and a unique room ID or use the selected period.")

    def missing(reason):
        return reply("unavailable", reason)

    if q in ("", "how much did we save", "compare", "what about last week", "which room", "peak", "waste", "savings"):
        return unclear()
    if q in ("show coverage", "how many readings are missing", "show missing readings"):
        c, a = r["coverage"], r["waste_coverage"]
        return reply("coverage", f'{c["intervals"]} of {c["expected"]} meter slots observed. '
                     f'{c["missing"]} missing. {a["intervals"]} observed slots have evidence to assess waste.',
                     meter=c, assessed=a)
    if q in ("show emissions", "what were our emissions", "how much co2 did we emit"):
        if not r["usage"] or r["usage"]["kg"] is None:
            return missing("Complete power and emissions factors are required for the observed intervals.")
        return reply("emissions", f'{metric(r["usage"], "kg")} kg CO2 from measured consumption. '
                     f'{r["coverage"]["percent"]}% coverage.', **r["usage"])
    if q in ("show suspected waste", "how much energy was wasted", "show excess energy"):
        if not r["waste"]:
            return missing("No assessable intervals. Check occupancy and schedule evidence.")
        return reply("waste", f'{metric(r["waste"])} kWh of suspected excess across '
                     f'{r["waste_coverage"]["intervals"]} assessed intervals. Check occupancy before acting.',
                     **r["waste"])
    if q in ("show signed cost change", "how much money did we save this period"):
        f = r["follow_up"]
        if not f["net"] or f["net"]["inr"] is None:
            return missing("Follow-up readings and complete applicable tariffs are required.")
        return reply("cost_change", f'Estimated signed change of INR {metric(f["net"], "inr")}. '
                     f'{f["intervals"]} observations, {f["missing"]} missing. Negative means higher costs.', **f)
    m = re.fullmatch(r"show (usage|waste|emissions|cost|coverage) (?:for|in) ([-\w.]+)", q)
    if m:
        room = find(m[2])
        if not room:
            return unclear()
        key = m[1]
        if key == "coverage":
            c = room["coverage"]
            return reply("room_coverage", f'{room["room"]} has {c["intervals"]} of {c["expected"]} '
                         f'meter slots, {c["missing"]} missing.', room=room["room"], **c)
        values = room["waste" if key == "waste" else "usage"]
        unit, label = {"cost": ("inr", "INR"), "emissions": ("kg", "kg CO2")}.get(key, ("kwh", "kWh"))
        if values is None or values[unit] is None:
            return missing("This room lacks the required measurements, evidence or rates.")
        measure = "suspected waste" if key == "waste" else key
        return reply("room_" + key, f'{room["room"]} {measure} is {num(values[unit])} {label}. '
                     f'{room["coverage"]["percent"]}% meter coverage.', room=room["room"], value=values[unit],
                     unit=unit, coverage=room["coverage"])
    if q in ("how much did we save this period", "show signed savings", "show follow-up"):
        f = r["follow_up"]
        if f["net"] is None:
            return missing(f'No complete follow-up readings. {f["missing"]} missing.')
        return reply("savings", f'{r["origin"]} signed estimate of {metric(f["net"])} kWh over '
                     f'{f["intervals"]} readings with {f["missing"]} missing.', **f)
    if q in ("when was the peak", "show observed peak", "what was peak demand"):
        p = r["peak"]
        if not p:
            return missing("No simultaneous interval covers all rooms.")
        return reply("peak", f'{num(p["kw"])} kW at {p["start"]}. {p["complete_slots"]} complete intervals.', **p)
    if q in ("when is tomorrow's peak", "show forecast peak"):
        if not r.get("forecast"):
            return missing("Request the analyst forecast view. A complete forecast curve is required.")
        fc = r["forecast"]
        p = fc["peak"]
        if "tomorrow" in q:
            # Tomorrow belongs to the campus clock at snapshot generation, even
            # when the report selection is historical. A rolling maximum alone
            # cannot establish the maximum for a partially covered calendar day.
            zone = campus_zone(r["timezone"])
            tomorrow = datetime.fromisoformat(r["generated_at"]).astimezone(zone).date() + timedelta(days=1)
            start = datetime.combine(tomorrow, time.min, zone).astimezone(timezone.utc)
            end = datetime.combine(tomorrow + timedelta(days=1), time.min, zone).astimezone(timezone.utc)
            issue = datetime.fromisoformat(fc["issued"]).astimezone(timezone.utc)
            peak_start = datetime.fromisoformat(p["start_local"]).astimezone(timezone.utc)
            if issue > start or issue + timedelta(hours=24) < end or not start <= peak_start < end:
                return missing("The issued 24 hours do not establish a full peak for tomorrow. Try Show forecast peak.")
        return reply("forecast", f'Peak within the issued 24 hours is {num(p["kw"])} kW at {p["start_local"]}, issued {fc["issued"]}. '
                     f'{p["covered_rooms"]}/{p["total_rooms"]} rooms. Leading room {p["contributors"][0]["room"]}.', **fc)
    if q in ("show consumption", "how much energy did we use", "show energy cost"):
        if not r["usage"]:
            return missing("No power readings in the selected period.")
        if q == "show energy cost" and r["usage"]["inr"] is None:
            return missing("The selected readings lack complete tariff history.")
        return reply("consumption", f'{metric(r["usage"])} kWh, INR {metric(r["usage"],"inr")}. '
                     f'{r["coverage"]["percent"]}% coverage.', **r["usage"])
    m = re.fullmatch(r"which (room|lab) had (?:the )?most (?:suspected )?waste( last week| this period)?", q)
    if m:
        if m[2] == " last week":
            today = datetime.fromisoformat(r["generated_at"]).astimezone(
                campus_zone(r["timezone"])).date()
            sunday = today - timedelta(days=today.weekday() + 1)
            if r["end"] != str(sunday) or r["start"] != str(sunday - timedelta(days=6)) or r["origin"] == "Simulation":
                return reply("clarify", "Select the previous Monday through Sunday and use the selected period.")
        rooms = [x for x in r["rooms"] if x["hours"] and (m[1] == "room" or "lab" in x["type"].casefold())]
        if not rooms:
            if not any(x["waste"] is not None for x in r["rooms"]
                       if m[1] == "room" or "lab" in x["type"].casefold()):
                return missing("No assessable intervals for that room type.")
            return missing("No qualifying excess in assessed intervals for that room type.")
        # The dashboard ranks by cost. A question about the most waste concerns kWh.
        top = max(rooms, key=lambda x: x["waste"]["kwh"])
        tied = [x["room"] for x in rooms if x["waste"]["kwh"] == top["waste"]["kwh"]]
        if len(tied) > 1:
            costs = {x["room"]: x["waste"]["inr"] for x in rooms if x["room"] in tied}
            return reply("ranking", f'{", ".join(tied)} tied at {metric(top["waste"])} kWh per room.',
                         rooms=tied, kwh=top["waste"]["kwh"], costs_inr=costs)
        return reply("ranking", f'{", ".join(tied)} at {metric(top["waste"])} kWh, INR {metric(top["waste"],"inr")} '
                     f'per room. Leading room coverage {top["coverage"]["percent"]}%.', rooms=tied, **top["waste"])
    m = re.fullmatch(r"why was ([-\w.]+) flagged", q)
    if m:
        x = find(m[1])
        if not x:
            return unclear()
        if x["waste"] is None:
            return missing("No assessable intervals. Check meter, occupancy and schedule coverage.")
        if not x["hours"]:
            return missing("No qualifying excess for that room in the selected period.")
        return reply("evidence", f'{x["room"]} exceeded idle by more than 0.15 kW outside class. '
                     f'{x["counted"]} counted empty and {x["estimated"]} inferred intervals. '
                     f'Last end {x["last"]}. {"Permitted load listed" if x["eligible"] else "Review only"}.',
                     counted=x["counted"], estimated=x["estimated"], eligible=x["eligible"], last=x["last"])
    m = re.fullmatch(r"compare (usage|waste) (?:in |for )?([-\w.]+) (?:and|vs) ([-\w.]+)", q)
    if m:
        x, y = find(m[2]), find(m[3])
        if not x or not y or x == y:
            return unclear()
        if not x["usage"] or not y["usage"]:
            return missing("Both rooms need meter readings.")
        if m[1] == "waste" and (x["waste"] is None or y["waste"] is None):
            return missing("Both rooms need assessable occupancy or schedule evidence.")
        def describe(row):
            return f'{row["room"]} {metric(row[m[1]])} kWh ({row["coverage"]["percent"]}% coverage)'
        return reply("compare", describe(x) + " vs " + describe(y), first=x[m[1]], second=y[m[1]])
    return reply("unsupported", "Only supported read-only impact questions are available.")
