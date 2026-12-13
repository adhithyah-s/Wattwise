"""Offline-friendly views. Every amount is supplied by the impact snapshot."""
import csv
import io
import json
import os
from html import escape
from pathlib import Path
import subprocess


def num(value):
    return "Unavailable" if value is None else f"{value:,.2f}"


def metric(value, unit="kwh"):
    return num(value[unit] if value else None)


def factor_note(r):
    f = r["factors"]
    periods = r.get("rate_periods", [])
    if len(periods) > 1:
        description = f"{len(periods)} rate periods by interval start. The CSV lists the effective times."
    else:
        description = (f'INR {f["inr_per_kwh"] if f["inr_per_kwh"] is not None else "unavailable"} and '
                       f'{f["kg_per_kwh"] if f["kg_per_kwh"] is not None else "unavailable"} kg CO2 per kWh.')
    return (f'{f["source"]}, version {f["version"]}. {description} '
            'Missing rates leave affected totals unavailable. Fixed and demand charges are excluded.')


def basis(r):
    follow = ("Simulated reference minus actual consumption." if r["origin"] == "Simulation" else
              "Signed change from the pre-action load over complete 15-minute intervals. Negative values mean increased use.")
    assessed = r["waste_coverage"]
    return (f'Waste assessment covers {assessed["intervals"]} of {assessed["expected"]} metered intervals. '
            "Excess above idle must exceed 0.15 kW in an empty room outside class. "
            "Timetable estimates are identified separately. Dismissed intervals are excluded. " + follow)


def csv_bytes(r):
    out = io.StringIO(newline="")
    writer = csv.writer(out)
    def safe(v):
        if isinstance(v, str) and (v.lstrip().startswith(("=", "+", "-", "@")) or v.startswith(("\t", "\r", "\n"))):
            return "'" + v
        return v
    fields = ["snapshot", "generated_at", "origin", "campus", "timezone", "start", "end", "through", "revision", "method"]
    factors = r["factors"]
    writer.writerow(fields + ["sources"] + list(factors) + ["section", "room", "name", "time", "until", "status", "intervals",
                    "expected", "missing", "kwh", "inr", "kg_co2", "kw", "counted", "estimated", "eligible", "closed"])
    common = [r[k] for k in fields] + [", ".join(r["sources"])]
    def row(section, key="", name="", stamp="", until="", state="", counts=None, value=None, kw=None, room=None, closed=None, rate=None):
        counts, value, room = counts or {}, value or {}, room or {}
        effective = {**factors, **(rate or {})}
        writer.writerow(map(safe, common + [effective[k] for k in factors] + [section, key, name, stamp, until, state, counts.get("intervals"),
            counts.get("expected"), counts.get("missing"), value.get("kwh"), value.get("inr"), value.get("kg"),
            kw, room.get("counted"), room.get("estimated"), room.get("eligible"), closed]))
    row("consumption", counts=r["coverage"], value=r["usage"])
    row("suspected", counts=r["waste_coverage"], value=r["waste"])
    row("opportunity", state=r["opportunity_basis"], value=r["opportunity"])
    row("follow_up", counts=r["follow_up"], value=r["follow_up"]["net"])
    for period in r.get("rate_periods", []):
        row("rate_period", stamp=period["start"], until=period["end"], rate=period)
    if fc := r.get("forecast"):
        peak = fc["peak"]
        row("forecast_peak", stamp=peak["start_local"], until=peak["end_local"], state=fc["issued"], kw=peak["kw"])
        for item in peak["contributors"]:
            row("forecast_contribution", item["room"], stamp=peak["start_local"], state=item["method"], kw=item["kw"])
    if p := r["peak"]:
        row("observed_peak", stamp=p["start"], until=p["end"], kw=p["kw"])
        for c in p["contributors"]:
            row("contribution", c["room"], stamp=p["start"], until=p["end"], kw=c["kw"])
    for x in r["rooms"]:
        for k in ("usage", "waste", "opportunity"):
            row("room_" + k, x["room"], x["name"], x["last"] if k == "waste" else "",
                counts=x["coverage"] if k == "usage" else x["waste_coverage"] if k == "waste" else None,
                value=x[k], room=x)
    for a in r["decisions"]:
        row("decision", a["room"], "", a["time"], a["until"], a["state"], a, a["net"], closed=a["closed"])
    return out.getvalue().encode("utf-8-sig")


def pdf_bytes(r):
    r = dict(r, factors_note=factor_note(r), basis=basis(r))
    try:
        import reportlab
    except ImportError:
        # Local development can use a separate interpreter with the optional PDF dependency.
        exe = os.getenv("WATTWISE_REPORT_PYTHON") or Path.home() / ".cache/codex-runtimes/codex-primary-runtime/dependencies/python/python.exe"
        if not Path(exe).is_file():
            raise RuntimeError("Install the local report dependencies.")
        return subprocess.run([str(exe), "-I", "-B", str(Path(__file__).with_name("impact_pdf.py"))],
                              input=json.dumps(r).encode(), capture_output=True, check=True, timeout=30).stdout
    from .impact_pdf import render
    return render(r)


CSS = """
*{box-sizing:border-box}[hidden]{display:none!important}
body{margin:0;background:#f4f6f9;color:#162f42;font:16px/1.5 system-ui,sans-serif;overflow-wrap:anywhere}
main{max-width:1120px;margin:auto;padding:clamp(12px,3vw,36px)}
header{background:#102e43;color:white;padding:24px 5%;border-top:5px solid #17b59b}
header div{max-width:1050px;margin:auto}
strong,b{font-variant-numeric:tabular-nums}
h1,h2,p{margin:.3em 0}h1{letter-spacing:-.035em;font-size:clamp(1.7rem,4vw,2.4rem)}
h2{font-size:1.18rem;margin-bottom:.65em}small{font-size:.87rem;color:#486173}
header small{color:#96efe0;letter-spacing:.12em;font-weight:700}
section,.tile{background:white;padding:clamp(14px,2vw,24px);border:1px solid #dce4eb;border-radius:12px;margin-bottom:16px}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(216px,100%),1fr));gap:12px}
.tile b{display:block;font-size:1.52rem;color:#096859;margin:5px 0}
.tile small{display:block}a{color:#075b75;font-weight:600}
nav,form{display:flex;gap:12px;align-items:end;flex-wrap:wrap;margin:0 0 18px}
label{max-width:100%}input,select,button,.link{display:block;max-width:100%;min-height:44px;font:inherit;border-radius:6px;padding:8px 12px;background:white;border:1px solid #a2b3c1;color:#0c465a}
button,.link{cursor:pointer;background:#076958;color:white;text-decoration:none;border-color:#076958}
:focus-visible{outline:3px solid #bb6800;outline-offset:3px}
.row{display:grid;grid-template-columns:1.5fr 1fr 1fr 1.45fr;align-items:center;gap:16px;border-top:1px solid #e6ebef;padding:15px 0}
.row small{display:block}.bar{height:6px;border-radius:4px;background:#12a58d;margin:7px 0}
.note{border-left:5px solid #0b9480}.warn{border-left:5px solid #c58112}
summary{cursor:pointer;padding:10px 0;font-weight:650}
@media(max-width:680px){.row{grid-template-columns:1fr 1fr;gap:9px}.tile{margin-bottom:0}.grid{margin-bottom:15px}}
@media(max-width:360px){.row{grid-template-columns:1fr}}
@media print{nav,form{display:none}section,.tile,.row{break-inside:avoid}body{background:white}}
"""


def page(title, eyebrow, subtitle, body):
    return f"""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{escape(title)} | WattWise</title><style>{CSS}</style>
<header><div><small>WATTWISE &nbsp; / &nbsp; {escape(eyebrow)}</small>
<h1>{escape(title)}</h1>{escape(subtitle)}</div></header><main>{body}</main></html>"""


def readiness(x):
    s = x["readiness"]
    notes = []
    if not s["has_power"]:
        notes.append("Add a meter interval via CSV, a device or Set count now.")
    if not s["has_count"]:
        notes.append("Enter a measured people count.")
    if not s["has_schedule"]:
        notes.append("Add a weekly timetable. Until then a measured count is required.")
    if not x["eligible"]:
        notes.append("Review only. Check running inventory and shutdown permission.")
    if s["first_gap"]:
        notes.append("First missing end " + s["first_gap"])
    return " ".join(notes) or "Inputs present. Check freshness before acting."


def dashboard(r, base=None):
    c, f = r["coverage"], r["follow_up"]
    period = f'{r["start"]} to {r["end"]} · {r["timezone"]}'
    parts = []
    if base:
        parts.append(f"""<form method="get"><label>From<input type="date" name="start" required value="{r['start']}"></label>
<label>Through<input type="date" name="end" required value="{r['end']}"></label><button>Update period</button>
<a class="link" href="{base}?snapshot={r['snapshot']}&amp;format=pdf">Get PDF</a>
<a class="link" href="{base}?snapshot={r['snapshot']}&amp;format=csv">Get CSV</a><a href="/">Back to console</a></form>""")
        if r["origin"] == "Simulation":
            parts.append('<nav><a href="/api/impact/calendar">Open academic calendar</a></nav>')
        elif r["origin"] == "Analyst":
            parts.append(f'<nav><a href="?forecast=true&amp;start={r["start"]}&amp;end={r["end"]}">Include latest forecast</a></nav>')
            if "forecast" in r:
                peak = r["forecast"]["peak"]
                parts.append(f"""<section><h2>Latest 24-hour forecast</h2>
<strong>{num(peak["kw"])} kW</strong> at {peak["start_local"]} · {peak["covered_rooms"]}/{peak["total_rooms"]} rooms
<p>Leading contributors · {" · ".join(escape(x["room"]) + " " + num(x["kw"]) + " kW" for x in peak["contributors"][:5])}</p>
<p>Issued {r["forecast"]["issued"]} · Independent of the historical selection</p></section>""")
    percent = f'{c["percent"]}%' if c["percent"] is not None else "No intervals due"
    parts.append(f"""<section class="{'warn' if c['missing'] or r['partial'] else 'note'}">
<strong>{percent} coverage</strong> &nbsp; {c['intervals']:,} of {c['expected']:,} room intervals · {c['missing']:,} missing
<p>{escape(r['next_step'])}</p><small>Through {r['through']} · {'Partial period' if r['partial'] else 'Completed period'}</small></section>""")
    tiles = [("Consumption", r["usage"], "Metered intervals"), ("Suspected excess", r["waste"], "Outside class and empty"),
             ("Opportunity", r["opportunity"], r["opportunity_basis"]),
             ("Signed follow-up", f["net"], f'{f["intervals"]} observed · {f["missing"]} missing')]
    parts.append('<div class="grid">')
    for label, value, note in tiles:
        amount = (f'<b>{metric(value)} kWh</b>INR {metric(value,"inr")}<small>{metric(value,"kg")} kg CO2</small>'
                  if value else '<b>Unavailable</b>')
        parts.append(f'<div class="tile">{label}{amount}<small>{note}</small></div>')
    parts.append('</div><section><h2>Observed campus peak</h2>')
    if p := r["peak"]:
        ties = f' · {p["ties"]} ties' if p["ties"] > 1 else ""
        parts.append(f'<b>{num(p["kw"])} kW</b> · {p["start"]} · {p["complete_slots"]} simultaneous intervals{ties}<p>')
        parts.append(" · ".join(f'{escape(x["room"])} {num(x["kw"])} kW' for x in p["contributors"]) + "</p>")
    else:
        parts.append("No interval covers all rooms.")
    rank = "cost" if r.get("ranking_unit", "inr") == "inr" else "energy (incomplete tariffs)"
    parts.append(f"</section><section><h2>Rooms by suspected avoidable {rank}</h2>")
    scale = max((x["waste"]["kwh"] for x in r["rooms"] if x["waste"]), default=0) or 1
    for x in r["rooms"]:
        w, cover = x["waste"], x["coverage"]
        parts.append(f"""<div class="row"><div><strong>{escape(x['name'])}</strong><small>{escape(x['room'])}</small>
<div class="bar" style="width:{100*w['kwh']/scale if w else 0:.2f}%"></div></div>
<div>{metric(x['usage'])}<small>kWh consumed · {cover['intervals']}/{cover['expected']} slots</small></div>
<div>INR {metric(w,'inr')}<small>{metric(w)} kWh · {x['hours']:g} h</small></div>
<div>{'Permitted load listed' if x['eligible'] else 'Review only'}<small>{x['counted']} counted · {x['estimated']} inferred
<br>Last excess end {x['last'] or 'unavailable'}</small></div></div>""")
    parts.append("</section><section><h2>Decisions and follow-up</h2>")
    if not r["decisions"]:
        parts.append("No decisions in this period.")
    for a in r["decisions"]:
        parts.append(f"""<div class="row"><div>{escape(a['room'])}<small>{a['state']}</small></div>
<div>{a['time']}<small>Decision or issue</small></div><div>{metric(a['net'])}<small>Signed kWh · {a['missing']} missing</small></div>
<div>{'Closed' if a['closed'] else 'Open'}<small>Until {a['until']}</small></div></div>""")
    parts.append("</section>")
    if base:
        parts.append(f"""<script defer src="/api/impact/companion.js"></script>
<section><h2>Ask about this report</h2>
<p>Try “Which room had the most waste?” or “How much did we save this period?”</p>
<form hidden method="post" id="question" data-snapshot="{r['snapshot']}">
<label>Read-only question<input name="question" required maxlength="180" size="50"></label>
<button>Check snapshot</button></form><p id="answer" role="status"></p>
<noscript>Questions require JavaScript. The report and exports work without it.</noscript></section>""")
    if r["rooms"][0]["readiness"]:
        parts.append("""<section><details><summary>Setup and forecast readiness</summary>
<p>Import reviewed schedule CSVs in setup. For a PDF, use the local timetable preview tool first. Weather is optional.</p>""")
        for x in r["rooms"]:
            s = x["readiness"]
            parts.append(f"""<p><b>{escape(x['room'])}</b> · {s['continuous']}/192 consecutive · {s['weekly']}/96 weekly
<br><small>{escape(readiness(x))}</small></p>""")
        parts.append("</details></section>")
    parts.append(f"""<section><h2>How to read these figures</h2><p>{basis(r)}</p><p>{factor_note(r)}</p>
<small>Reading sources · {escape(", ".join(r["sources"]) or "No data")}<br>{period} · Revision {r['revision']} · {r['method']}<br>Snapshot {r['snapshot']} · Generated {r['generated_at']}</small></section>""")
    return page("Business impact", r["origin"].upper(), f'{r["campus"]} · {period}', "".join(parts))
