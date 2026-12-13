"""Print a single sanitized impact snapshot. No database or network access."""
from html import escape
from io import BytesIO
import json
import sys
import os
from pathlib import Path
from threading import RLock

from reportlab.lib.colors import HexColor
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


# ReportLab dynamic font objects carry per-document subset information.
# Do not use the same registered font in concurrent documents.
_pdf_lock = RLock()


def _fonts():
    folder = Path(os.getenv("WINDIR", "C:/Windows")) / "Fonts"
    files = [folder / "arial.ttf", folder / "arialbd.ttf"]
    if not all(p.is_file() for p in files):
        files = ["Vera.ttf", "VeraBd.ttf"]
    for name, path in zip(("WWText", "WWBold"), files):
        if name not in pdfmetrics.getRegisteredFontNames():
            pdfmetrics.registerFont(TTFont(name, str(path)))
    return {ord_ for ord_, glyph in pdfmetrics.getFont("WWText").face.charToGlyph.items() if glyph
            and pdfmetrics.getFont("WWBold").face.charToGlyph.get(ord_)}


def render(r):
    with _pdf_lock:
        return _document(r, _fonts())


def _document(r, glyphs):
    output = BytesIO()
    doc = SimpleDocTemplate(output, pagesize=A4, leftMargin=40, rightMargin=40, topMargin=62, bottomMargin=54,
                            title="WattWise | Business impact", author="WattWise")
    navy, teal, grey, pale = map(HexColor, ("#122f44", "#036b60", "#486073", "#edf5f5"))
    story = []
    unsupported = set()

    def decorate(c, doc):
        c.setFillColor(navy)
        c.rect(0, 798, 596, 44, stroke=0, fill=1)
        c.setFillColorRGB(1, 1, 1)
        c.setFont("WWBold", 11)
        c.drawString(45, 815, "WATTWISE    /    BUSINESS IMPACT")
        c.drawRightString(550, 815, r["origin"].upper())
        c.setFillColor(grey)
        c.setFont("WWText", 8)
        c.drawString(45, 31, f'Snapshot {r["snapshot"]}    |    {r["generated_at"]}    |    {r["method"]}')
        c.drawRightString(550, 31, f"Page {doc.page}")

    def para(label, size=10, bold=False, color=navy):
        text = str(label)
        unsupported.update(c for c in text if ord(c) not in glyphs)
        if unsupported:
            text = "".join(c if ord(c) in glyphs else f"[U+{ord(c):04X}]" for c in text)
        if size == 8.5 and len(text) > 180:
            text = text[:177] + "..."
        return Paragraph(escape(text), ParagraphStyle("text", fontName="WWBold" if bold else "WWText",
                         fontSize=size, leading=size * 1.3, textColor=color, splitLongWords=True))

    def head(label):
        story.extend([Spacer(1, 12), para(label, 13, True, teal), Spacer(1, 6)])
        story[-2].keepWithNext = True
        story[-1].keepWithNext = True

    def table(header, data, widths):
        cells = [[para(label, 8.5, True, pale) for label in header]]
        cells.extend([para(v, 8.5) for v in row] for row in data)
        grid = Table(cells, colWidths=widths, repeatRows=1, hAlign="LEFT")
        grid.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), navy),
                                   ("ROWBACKGROUNDS", (0, 1), (-1, -1), [pale, HexColor("#ffffff")]),
                                   ("VALIGN", (0, 0), (-1, -1), "TOP"),
                                   ("TOPPADDING", (0, 0), (-1, -1), 5),
                                   ("BOTTOMPADDING", (0, 0), (-1, -1), 5)]))
        story.append(grid)

    def amount(v, key="kwh"):
        return f"{v[key]:,.2f}" if v is not None and v[key] is not None else "N/A"

    def stamp(ts):
        return ts[:16].replace("T", " ") if ts else "-"

    c, f = r["coverage"], r["follow_up"]
    story.extend([para(r["campus"], 20, True), para(f'{r["start"]} to {r["end"]}   /   {r["timezone"]}   /   '
                  f'{len(r["rooms"])} rooms   /   revision {r["revision"]}', 11),
                  Spacer(1, 8), para(f'{c["intervals"]:,} of {c["expected"]:,} intervals observed. {c["missing"]:,} missing. '
                  f'{"Partial period" if r["partial"] else "Completed period"} through {r["through"]}.', 10, True, teal)])
    story.append(para("Data from " + (", ".join(r["sources"]) or "no available measurements") + ".", 9))
    head("Consumption and outcomes")
    rows = [("Consumption", r["usage"]), ("Suspected excess", r["waste"]),
            ("Opportunity", r["opportunity"]), ("Signed follow-up", f["net"])]
    table(["Measure", "kWh", "INR", "kg CO2"], [[label] + [amount(v, k) for k in ("kwh", "inr", "kg")]
          for label, v in rows], [175, 110, 110, 105])
    story.extend([Spacer(1, 5), para(f'Opportunity basis is {r["opportunity_basis"].lower()}. '
                  f'Follow-up covers {f["intervals"]} intervals with {f["missing"]} missing. N/A means unavailable.', 9)])
    if p := r["peak"]:
        ties = f' This maximum occurred {p["ties"]} times.' if p["ties"] > 1 else ""
        story.extend([Spacer(1, 6), para(f'Observed peak of {p["kw"]:,.2f} kW on {stamp(p["start"])} '
                          f'from {p["complete_slots"]} simultaneous readings.' + ties, 10, True)])
    else:
        story.append(para("Peak unavailable. No simultaneous readings across all rooms.", 10, True))
    head("Inspection priorities")
    story.append(para(r["next_step"]))
    top = [x for x in r["rooms"] if x["hours"]][:5]
    if top:
        story.append(Spacer(1, 5))
        table(["Room ID", "Last excess end", "Hours", "INR", "Count / inferred", "Inventory"],
              [[x["room"], stamp(x["last"]), x["hours"], amount(x["waste"], "inr"),
                f'{x["counted"]} / {x["estimated"]}', "Permitted" if x["eligible"] else "Review only"] for x in top],
              [93, 102, 44, 68, 91, 102])
    head("Method and assumptions")
    story.extend([para(r["basis"], 9), Spacer(1, 3), para(r["factors_note"], 9)])
    head("Decisions and measurement windows")
    if r["decisions"]:
        table(["Room ID", "Decision or issue", "State", "Window end", "Seen / gaps", "Net kWh"],
              [[a["room"], stamp(a["time"]), a["state"].replace("_", " "),
                stamp(a["until"]) + (" closed" if a["closed"] else " open"),
                f'{a["intervals"]} / {a["missing"]}', amount(a["net"])] for a in r["decisions"]],
              [80, 98, 77, 110, 70, 65])
    else:
        story.append(para("No decisions in this period."))
    story.append(PageBreak())
    story.append(para("Evidence and reconciliation", 18, True))
    story.append(para(f'{r["start"]} to {r["end"]}   /   {r["timezone"]}', 10))
    head("Room totals")
    if r["peak"]:
        story.extend([para(f'Contribution at {stamp(r["peak"]["start"])} local time. '
                           'Sum the last column for the simultaneous peak before display rounding.', 9), Spacer(1, 5)])
    peak = {x["room"]: x["kw"] for x in (r["peak"] or {}).get("contributors", [])}
    table(["Room / name", "Seen / due", "Use kWh", "Cost INR", "Excess kWh", "At peak kW"],
          [[x["room"] + " / " + x["name"], f'{x["coverage"]["intervals"]} / {x["coverage"]["expected"]}',
            amount(x["usage"]), amount(x["usage"], "inr"), amount(x["waste"]),
            f'{peak[x["room"]]:.2f}' if x["room"] in peak else "N/A"] for x in r["rooms"]],
          [144, 75, 66, 73, 73, 69])
    if fc := r.get("forecast"):
        p = fc["peak"]
        head("Latest forecast, separate from historical usage")
        story.append(para(f'Issued {fc["issued"]}. Projected peak {p["kw"]:,.2f} kW at {p["start_local"]} '
                          f'across {p["covered_rooms"]} of {p["total_rooms"]} rooms.'))
        story.append(para("Methods used by covered rooms include " + ", ".join(sorted({x["method"] for x in p["contributors"]})) + "."))
    if len(r.get("rate_periods", [])) > 1:
        head("Effective rates at the start of each interval")
        table(["From", "Until", "INR / kWh", "kg CO2 / kWh"],
              [[p["start"], p["end"], p["inr_per_kwh"] if p["inr_per_kwh"] is not None else "N/A",
                p["kg_per_kwh"] if p["kg_per_kwh"] is not None else "N/A"] for p in r["rate_periods"]],
              [152, 152, 92, 104])
    head("How to reconcile the figures")
    for label, note in [
        ("Coverage", "Each average kW reading covers the preceding 15 minutes. A full day normally has 96 intervals per room. Missing intervals are excluded from consumption."),
        ("Priorities", "Rankings use suspected excess above idle. Counted intervals have a recent empty reading. Inferred intervals use the timetable. Check both before intervening."),
        ("Follow-up", "Positive values indicate a reduction. A negative value indicates higher load. Only observed intervals count toward the signed estimate. Open windows can change."),
        ("Rounding", "Totals use unrounded energy. Displayed rows can differ by a small amount when summed. Compare the summary rows in the CSV using the same snapshot identifier.")]:
        story.extend([Spacer(1, 5), para(label, 10, True, teal), para(note, 9)])
    if unsupported:
        story.append(para("Some characters appear as Unicode codes in square brackets. "
                          "Use the matching UTF-8 CSV for original names.", 9, True, teal))
    doc.build(story, onFirstPage=decorate, onLaterPages=decorate)
    return output.getvalue()


if __name__ == "__main__":
    sys.stdout.buffer.write(render(json.load(sys.stdin)))
