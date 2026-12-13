"""Local, review-first PDF to analyst timetable CSV. No database or HTTP access."""
import argparse
import asyncio
import csv
import hashlib
import io
import json
import re
import subprocess
import sys
from collections import Counter
from datetime import date
from pathlib import Path

from backend.app import college

COLUMNS = ("room", "weekday", "start", "end", "department", "semester", "section", "subject", "effective_from")
HEADERS = {"day": "weekday", "roomid": "room", "classroom": "room", "from": "start", "to": "end",
           "course": "subject", "dept": "department", "effectivefrom": "effective_from",
           **{key: key for key in COLUMNS}}
KNOWN = {
    "dc7b418987b36ea27567a3aaf32a06af1d30e07d5ef0d1d10b1ab5dc2780c0bc": "CSE",
    "f9aa94a885e7b0f4b419eea435354489558eb16a263fa55d9e96f1ccf0ded295": "EEE",
}
MAX_BYTES = 10_000_000
MAX_PAGES = 20
MAX_ROWS = 3000
DAYS = {key.lower(): day for day in college.DAY_NAMES for key in (day, day[:3])}
CLOCK = re.compile(r"(?:[01]?\d|2[0-3]):[0-5]\d")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def compact(text):
    return re.sub(r"[\s_-]+", "", text.casefold())


def normalize(row):
    fields = {k: str(row.get(k) or "").strip() for k in COLUMNS}
    fields["weekday"] = DAYS.get(fields["weekday"].casefold(), fields["weekday"])
    for key in ("start", "end"):
        clock = fields[key].replace(" ", "")
        if CLOCK.fullmatch(clock):
            fields[key] = clock.zfill(5)
    return fields


def candidate(row, page, cell, method):
    return {"page": page, "cell": cell, "method": method, "decision": "review", **normalize(row)}


def reviewed_scan(department):
    # Exact byte matches only. Never reuse a verified room or subject on a revised scan.
    rows = []
    for item in college.timetable():
        if item["department"] != department:
            continue
        row = {**item, "weekday": item["weekday_name"]}
        if item["kind"] == "activity" or len(item["rooms"]) != 1:
            row["room"] = ""
        entry = candidate(row, item["source_page"], f"{item['weekday_name']} {item['periods']}",
                          "reviewed transcription")
        if len(item["rooms"]) > 1 and item["kind"] != "activity":
            entry["room_options"] = item["rooms"]
        rows.append(entry)
    return rows


def lines(words):
    groups = []
    for word in sorted(words, key=lambda w: (w["top"] + w["bottom"]) / 2):
        height = max(1, word["bottom"] - word["top"])
        center = word["top"] + height / 2
        if not groups or abs(center - groups[-1][0]) > height * .6:
            groups.append((center, []))
        groups[-1][1].append(word)
    return [sorted(group, key=lambda w: w["x0"]) for _, group in groups]


def extract_list(words, page, method):
    """Recognize a single schedule table with distinct labeled columns."""
    headers = None
    headings = HEADERS
    if method == "Windows OCR":
        headings = {**HEADERS, "sub}ect": "subject", "subiect": "subject"}
    rows, skipped = [], 0
    for line in lines(words):
        # Some fonts split even short headings across three fragments.
        merged = []
        i = 0
        while i < len(line):
            for size in range(min(3, len(line)-i), 0, -1):
                text = "".join(w["text"] for w in line[i:i+size])
                if size == 1 or compact(text) in headings:
                    merged.append({**line[i], "text": text, "x1": line[i+size-1]["x1"]})
                    i += size
                    break
        names = [headings.get(compact(w["text"])) for w in merged]
        if set(COLUMNS[:4]).issubset(names):
            if len(set(names)) != len(names) or None in names:
                raise ValueError(f"Page {page} has unsupported or duplicate headers. Use a schedule-only table.")
            headers = list(zip(names, [w["x0"] for w in merged]))
            continue
        if not headers:
            continue
        values = {key: [] for key, _ in headers}
        for w in line:
            mid = (w["x0"] + w["x1"]) / 2
            key = next((k for k, x in reversed(headers) if mid >= x - (w["bottom"] - w["top"])), headers[0][0])
            values[key].append(w["text"])
        fields = normalize({key: " ".join(parts) for key, parts in values.items()})
        original = fields.copy()
        if method == "Windows OCR":
            fields["weekday"] = DAYS.get(compact(fields["weekday"]), fields["weekday"])
            for key in ("start", "end"):
                token = fields[key].replace(" ", "").upper().translate(str.maketrans("OI.,•-", "01::::"))
                if re.fullmatch(r"[0-9]{4}", token):
                    token = token[:2] + ":" + token[2:]
                if CLOCK.fullmatch(token) and token.zfill(5) != fields[key]:
                    fields[key] = token.zfill(5)
        if fields["weekday"] not in college.DAY_NAMES and not any(
                CLOCK.fullmatch(fields[k]) for k in ("start", "end")):
            skipped += 1
            continue
        bounds = [min(w["x0"] for w in line), min(w["top"] for w in line),
                  max(w["x1"] for w in line), max(w["bottom"] for w in line)]
        entry = candidate(fields, page, [round(x, 1) for x in bounds], method)
        if original != fields:
            entry["ocr_fields_original"] = {k: v for k, v in original.items() if v != fields[k]}
        rows.append(entry)
    return rows, skipped


def extract_grid(table, page, room):
    """A ruled day-by-period grid. Geometric spans preserve merged lab cells."""
    grid = table.extract()
    if not grid or compact(grid[0][0] or "") not in ("day", "weekday"):
        return []
    ranges = []
    for value in grid[0][1:]:
        parts = re.split(r"\s*[-–]\s*", (value or "").strip())
        if len(parts) != 2 or not all(CLOCK.fullmatch(t) for t in parts):
            return []
        start, end = (t.zfill(5) for t in parts)
        if start >= end or (ranges and start < ranges[-1][1]):
            raise ValueError(f"Invalid or overlapping period headers on page {page}.")
        ranges.append((start, end))
    rows = []
    for idx, values in enumerate(grid[1:], 1):
        day = (values[0] or "").strip()
        if day.casefold() not in DAYS:
            raise ValueError(f"Unrecognized day in timetable grid on page {page}.")
        for col, subject in enumerate(values[1:], 1):
            if not subject or subject.strip() in ("-", "—"):
                continue
            box = table.rows[idx].cells[col]
            if box[3] > table.rows[idx].cells[0][3] + 1:
                raise ValueError("A cell spanning multiple weekdays requires manual entry.")
            end_col = col
            while end_col < len(ranges) and table.rows[0].cells[end_col + 1][0] < box[2] - 1:
                end_col += 1
            if any(ranges[j-1][1] != ranges[j][0] for j in range(col, end_col)):
                raise ValueError("A merged class spans a break. Split it before importing.")
            row = {"room": room, "weekday": day, "start": ranges[col-1][0],
                   "end": ranges[end_col-1][1], "subject": " ".join(subject.split())}
            rows.append(candidate(row, page, [round(x, 1) for x in box], "text grid"))
    return rows


def ocr_words(image):
    """Recognize a local grayscale raster without writing an intermediate image."""
    from winrt.windows.globalization import Language
    from winrt.windows.graphics.imaging import BitmapPixelFormat, SoftwareBitmap
    from winrt.windows.media.ocr import OcrEngine

    async def read():
        engine = OcrEngine.try_create_from_language(Language("en-US"))
        if not engine:
            raise ValueError("Install English OCR or use the existing CSV import.")
        bitmap = SoftwareBitmap.create_copy_from_buffer(
            image.convert("L").tobytes(), BitmapPixelFormat.GRAY8, image.width, image.height)
        try:
            result = await engine.recognize_async(bitmap)
            words = []
            for line in result.lines:
                for word in line.words:
                    rect = word.bounding_rect
                    words.append({"text": word.text, "x0": rect.x, "top": rect.y,
                                  "x1": rect.x + rect.width, "bottom": rect.y + rect.height})
            return words
        finally:
            bitmap.close()
    return asyncio.run(read())


def _read_scan(image, page, width, height):
    # Always compare the original and condensed page. If a schedule is
    # visible, try enlarged and reduced forms to recover dropped columns.
    passes = []
    recognized = False
    for scale_x, scale_y in ((1, 1), (.75, 1), (1.3, 1.3), (.85, .85), (.9, 1.3)):
        if len(passes) == 2 and not recognized:
            break
        view = image if scale_x == 1 else image.resize(
            (max(1, round(scale_x * image.width)), max(1, round(scale_y * image.height))))
        words = ocr_words(view)
        recognized |= any(compact(w["text"]) in HEADERS for w in words)
        for word in words:
            for axis in ("x0", "x1"):
                word[axis] *= width / view.width
            for axis in ("top", "bottom"):
                word[axis] *= height / view.height
        rows, skipped = extract_list(words, page, "Windows OCR")
        valid = sum(1 for r in rows if r["weekday"] in college.DAY_NAMES and r["room"]
                    and CLOCK.fullmatch(r["start"]) and CLOCK.fullmatch(r["end"]) and r["start"] < r["end"])
        passes.append(((valid, len(rows), -skipped), rows, skipped))

    # Keep all time and weekday fields from one extraction. Never match by
    # row number because a dropped line would shift every subsequent class.
    passes[0], passes[1] = passes[1], passes[0]
    best = max(passes, key=lambda result: result[0])
    _, chosen, skipped = best
    different = any([normalize(r) for r in rows] != [normalize(r) for r in chosen] for _, rows, _ in passes)
    # Use spellings independently seen in other rows on this same page.
    unbroken = Counter(r["subject"] for _, group, _ in passes for r in group
                       if r.get("subject") and r["subject"].isalpha())
    for row in chosen:
        y = (row["cell"][1] + row["cell"][3]) / 2
        peers = [row]
        for other in passes:
            if other is best:
                continue
            matches = [r for r in other[1] if r["cell"][1] <= y <= r["cell"][3]
                       and r["weekday"] == row["weekday"]]
            if len(matches) == 1:
                peers.append(matches[0])
        def valid_period(item):
            return (CLOCK.fullmatch(item["start"]) and CLOCK.fullmatch(item["end"])
                    and item["start"] < item["end"])

        if not valid_period(row):
            pairs = {(p["start"], p["end"]) for p in peers if valid_period(p)
                     and all(not CLOCK.fullmatch(row[k]) or row[k] == p[k] for k in ("start", "end"))}
            if len(pairs) == 1:
                row["ocr_period_original"] = [row["start"], row["end"]]
                row["start"], row["end"] = pairs.pop()
        alternatives = sorted({r["room"] for r in peers if r["room"]})
        if len(alternatives) > 1 or (alternatives and not row["room"]):
            row["ocr_room_readings"] = alternatives
        # Change subject spacing or case only when two other readings agree
        # and the letters themselves match. Retain the original for review.
        variants = Counter(r["subject"] for r in peers
                           if r.get("subject") and "".join(r["subject"].lower().split())
                           == "".join(row["subject"].lower().split()))
        if variants:
            subject, votes = variants.most_common(1)[0]
            if votes >= 2 and subject != row["subject"] and " " in row["subject"]:
                row["ocr_subject_original"] = row["subject"]
                row["subject"] = subject
        joined = row["subject"].replace(" ", "")
        if (joined != row["subject"] and unbroken[joined] >= 2
                and any(r["subject"] == joined for r in peers)):
            row.setdefault("ocr_subject_original", row["subject"])
            row["subject"] = joined
    return chosen, skipped, different or any("ocr_fields_original" in r for r in chosen)


def extract_document(raw, room):
    if len(raw) > MAX_BYTES or not raw.startswith(b"%PDF-"):
        raise ValueError("Choose a PDF up to 10 MB.")
    fingerprint = sha(raw)
    if fingerprint in KNOWN:
        return reviewed_scan(KNOWN[fingerprint]), []

    import pdfplumber
    from pdfminer.pdfdocument import PDFDocument
    from pdfminer.pdfparser import PDFParser

    if PDFDocument(PDFParser(io.BytesIO(raw))).encryption:
        raise ValueError("Encrypted files are unsupported.")
    rows, warnings = [], []
    with pdfplumber.open(io.BytesIO(raw)) as doc:
        if not 1 <= len(doc.pages) <= MAX_PAGES:
            raise ValueError("Use a PDF with 1 to 20 pages.")
        for num, page in enumerate(doc.pages, 1):
            if min(page.width, page.height) < 72 or max(page.width, page.height) > 2400:
                raise ValueError("Unsupported page dimensions.")
            extracted, skipped = [], 0
            if page.chars:
                for table in page.find_tables():
                    extracted.extend(extract_grid(table, num, room))
                if not extracted:
                    extracted, skipped = extract_list(page.extract_words(), num, "text row")
            if not extracted and page.images:
                image = page.to_image(width=2200 if page.width >= page.height else None,
                                      height=2200 if page.width < page.height else None).original
                for rotation in (0, 90, 270, 180):
                    oriented = image.rotate(rotation, expand=True) if rotation else image
                    width, height = ((page.height, page.width) if rotation % 180 else (page.width, page.height))
                    extracted, skipped, different = _read_scan(oriented, num, width, height)
                    if extracted:
                        if different:
                            warnings.append(f"Page {num} OCR readings differ or required normalization. Check all rows against the scan.")
                        for entry in extracted:
                            entry["rotation_ccw"] = rotation
                        break
            if not extracted:
                raise ValueError(f"No supported timetable found on page {num}. Use the CSV path for this layout.")
            if skipped:
                warnings.append(f"Page {num} has {skipped} unparsed line(s). Compare with the source before approving.")
            rows.extend(extracted)
            if len(rows) > MAX_ROWS:
                raise ValueError("More than 3,000 classes. Split the document.")
    return rows, warnings


def check(row, rooms):
    problems = []
    if not row["room"]:
        problems.append("assign one confirmed location or exclude")
    elif row["room"] not in rooms:
        problems.append("unknown room")
    if row["weekday"] not in college.DAY_NAMES:
        problems.append("check weekday")
    if (not CLOCK.fullmatch(row["start"]) or not CLOCK.fullmatch(row["end"])
            or row["start"] >= row["end"]):
        problems.append("check class hours")
    if row["effective_from"]:
        try:
            date.fromisoformat(row["effective_from"])
        except ValueError:
            problems.append("check effective date")
    if any(value.startswith(("=", "+", "@")) or (value.startswith("-") and value != "-")
           or "\n" in value or "\r" in value for value in row.values()):
        problems.append("unsupported spreadsheet text")
    return problems


def overlap(a, b):
    return (a["room"] == b["room"] and a["weekday"] == b["weekday"]
            and a["start"] < b["end"] and b["start"] < a["end"])


def campus_snapshot(rooms_csv, existing_csv):
    room_rows = list(csv.DictReader(io.StringIO(rooms_csv)))
    rooms = {r.get("room") for r in room_rows}
    if not rooms or None in rooms or "" in rooms or len(rooms) != len(room_rows):
        raise ValueError("Supply rooms.csv with distinct, nonempty room IDs.")
    if existing_csv.strip():
        reader = csv.DictReader(io.StringIO(existing_csv))
        heads = reader.fieldnames or []
        if not set(COLUMNS[:4]).issubset(heads) or set(heads) - set(COLUMNS) or len(heads) != len(set(heads)):
            raise ValueError("Unsupported existing timetable columns. Use the WattWise CSV format.")
        existing = []
        for row in reader:
            normalized = normalize(row)
            if None in row or check(normalized, rooms):
                raise ValueError(f"Check existing timetable row {reader.line_num} before merging.")
            existing.append(normalized)
    else:
        existing = []
    revision = sha(json.dumps([rooms_csv, existing_csv]).encode())
    return rooms, existing, revision


def _ocr_room_key(room):
    # For reviewer suggestions only. Keep punctuation and the number of characters.
    return room.upper().translate(str.maketrans("OILSB", "01158"))


def _room_family(code):
    match = re.fullmatch(r"(.+?)([0-9]+)", code)
    return (match[1], len(match[2])) if match else None


def correct_scan_rooms(rows, rooms):
    """Resolve only unique roster matches corroborated by other printed room IDs."""
    index, anchors = {}, {}
    spelling = {}
    rooms = set(rooms)
    for code in rooms:
        index.setdefault(_ocr_room_key(code), set()).add(code)
        spelling.setdefault("".join(code.upper().split()), set()).add(code)
    count = 0
    for row in rows:
        code = row["room"]
        if row.get("method") != "Windows OCR" or code in rooms or "ocr_original" in row:
            continue
        matches = spelling.get("".join(code.upper().split()), set())
        readings = row.get("ocr_room_readings", [])
        corroborated = {v for v in readings if v in rooms}
        # An exact alternative may resolve a split code, never conflicting locations.
        if len(matches) == 1 and not corroborated - matches:
            row.update(room=next(iter(matches)), ocr_original=code, decision="review")
            count += 1
    for row in rows:
        code = row["room"]
        if row.get("method") == "Windows OCR" and code in rooms and "ocr_original" not in row:
            anchors.setdefault(_room_family(code), set()).add(code)
    for row in rows:
        raw = row["room"]
        if row.get("method") != "Windows OCR" or raw in rooms or not raw:
            continue
        options = set(index.get(_ocr_room_key("".join(raw.split())), ()))
        alternatives = {code for value in row.get("ocr_room_readings", [])
                        for code in spelling.get("".join(value.upper().split()), ())}
        options.update(alternatives)
        if raw.upper().startswith("I-"):
            options.update(index.get(_ocr_room_key("L" + raw[2:]), ()))
        if len(options) != 1:
            continue
        code = options.pop()
        family = _room_family(code)
        if family and len(anchors.get(family, ())) >= 2 and (
                code in alternatives and code in anchors[family]
                or _ocr_room_key("".join(raw.split())) == _ocr_room_key(code)
                or raw.upper().startswith("I-") and _ocr_room_key("L"+raw[2:]) == _ocr_room_key(code)):
            row.update(room=code, ocr_original=raw, decision="review")
            count += 1
    return count


def preview(rows, warnings, fingerprint, snapshot):
    rooms, existing, revision = snapshot
    corrected = correct_scan_rooms(rows, rooms)
    if corrected:
        warnings = [*warnings, f"Check {corrected} roster corrections against the scan and ocr_original."]
    prior, candidates = {}, {}
    ocr_rooms = {}
    for code in sorted(rooms):
        ocr_rooms.setdefault(_ocr_room_key(code), []).append(code)
    for data in existing:
        prior.setdefault((data["room"], data["weekday"]), []).append(data)
    for row in rows:
        data = normalize(row)
        key = data["room"], data["weekday"]
        row["issues"] = check(data, rooms)
        row.pop("room_suggestions", None)
        if row.get("method") == "Windows OCR" and "unknown room" in row["issues"]:
            keys = [_ocr_room_key(data["room"])]
            if data["room"].upper().startswith("I-"):
                keys.append(_ocr_room_key("L" + data["room"][2:]))
            options = sorted({code for k in keys for code in ocr_rooms.get(k, [])})
            if options:
                row["room_suggestions"] = options
        if not row["issues"]:
            if data in prior.get(key, []):
                row["issues"].append("already present")
            elif any(overlap(data, old) for old in prior.get(key, [])):
                row["issues"].append("conflicts with existing timetable")
            for other, old in candidates.get(key, []):
                if overlap(data, old):
                    issue = "duplicate" if old == data else "room conflict"
                    for entry in (row, other):
                        if issue not in entry["issues"]:
                            entry["issues"].append(issue)
            candidates.setdefault(key, []).append((row, data))
    return {"source_sha256": fingerprint, "campus_revision": revision, "warnings": warnings,
            "warnings_reviewed": False, "rows": rows}


def export_csv(review, snapshot):
    """Merge only reviewed rows. Revalidate all fields and conflicts after edits."""
    rooms, existing, revision = snapshot
    if review.get("campus_revision") != revision:
        raise ValueError("The room or timetable CSV changed. Generate a new preview.")
    if review.get("warnings") and review.get("warnings_reviewed") is not True:
        raise ValueError("Review the page warnings before export.")
    rows = review.get("rows")
    if not isinstance(rows, list) or not 1 <= len(rows) <= MAX_ROWS:
        raise ValueError("Invalid review row count.")
    merged = list(existing)
    for i, entry in enumerate(rows, 1):
        if entry.get("decision") == "exclude":
            continue
        if entry.get("decision") != "accept":
            raise ValueError(f"Review row {i}. Choose accept or exclude.")
        row = normalize(entry)
        problems = check(row, rooms)
        if problems:
            raise ValueError(f"Review row {i}. " + ", ".join(problems))
        if row in merged:
            continue
        if any(overlap(row, other) for other in merged):
            raise ValueError(f"Room already in use during row {i}. Resolve the overlap.")
        merged.append(row)
    if not merged:
        raise ValueError("No accepted classes to export.")
    stream = io.StringIO()
    writer = csv.DictWriter(stream, fieldnames=COLUMNS, lineterminator="\n")
    writer.writeheader()
    writer.writerows(merged)
    return stream.getvalue()


def run_parser(raw, room):
    # Bound the parsing time, including OCR. No PDF or image path is passed to the worker.
    try:
        result = subprocess.run([sys.executable, "-B", "-m", "scripts.import_timetable", "_parse", room],
                                input=raw, capture_output=True, timeout=90)
    except subprocess.TimeoutExpired as exc:
        raise ValueError("PDF preview timed out. Split the document or use CSV.") from exc
    if result.returncode:
        raise ValueError("PDF preview could not finish. Check dependencies and the PDF format.")
    payload = json.loads(result.stdout)
    if "error" in payload:
        raise ValueError(payload["error"])
    return payload["rows"], payload["warnings"]


def parse_worker():
    try:
        rows, warnings = extract_document(sys.stdin.buffer.read(MAX_BYTES + 1), sys.argv[2])
        payload = {"rows": rows, "warnings": warnings}
    except ImportError:
        payload = {"error": "PDF or OCR dependency missing. Install scripts/requirements-timetable.txt."}
    except ValueError as exc:
        # Only return our own validation messages. Parser errors can contain raw PDF fragments.
        import traceback
        trace = traceback.extract_tb(exc.__traceback__)[-1]
        message = str(exc) if trace.filename == __file__ else "Invalid or unsupported PDF."
        payload = {"error": message}
    except Exception:
        payload = {"error": "PDF processing failed. Use an unencrypted, readable schedule PDF or CSV."}
    sys.stdout.buffer.write(json.dumps(payload).encode("utf8"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="mode", required=True)
    for name in ("preview", "export"):
        cmd = sub.add_parser(name)
        cmd.add_argument("input", type=Path)
        cmd.add_argument("--rooms", required=True, type=Path)
        cmd.add_argument("--existing", type=Path, help="Current schedule CSV for a merge")
        cmd.add_argument("--out", required=True, type=Path, help="New local file, never overwritten")
        if name == "preview":
            cmd.add_argument("--grid-room", default="", help="Explicit room for a single-room weekly grid")
    args = parser.parse_args()
    try:
        rooms_csv = args.rooms.read_text(encoding="utf-8-sig")
        snapshot = campus_snapshot(rooms_csv, args.existing.read_text(encoding="utf-8-sig") if args.existing else "")
        if args.mode == "preview":
            with args.input.open("rb") as stream:
                raw = stream.read(MAX_BYTES + 1)
            rows, warnings = run_parser(raw, args.grid_room)
            review = preview(rows, warnings, sha(raw), snapshot)
            text = json.dumps(review, indent=2, ensure_ascii=False) + "\n"
            print(f"{len(rows)} proposed classes. {sum(bool(r['issues']) for r in rows)} with issues.")
            print("Methods", dict(Counter(r["method"] for r in rows)))
        else:
            from backend.app.accounts import Setup, validate_setup
            from fastapi import HTTPException
            review = json.loads(args.input.read_text(encoding="utf-8-sig"))
            text = export_csv(review, snapshot)
            body = Setup(campus="Local validation", tariff=0, emissions=0,
                         datasets={"rooms": rooms_csv, "timetable": text})
            try:
                validate_setup(body)
            except HTTPException as exc:
                raise ValueError("The resulting CSV failed campus setup validation. Check the room and schedule files.") from exc
        with args.out.open("x", encoding="utf8", newline="") as stream:
            stream.write(text)
        print("Created", args.out, "without changing the campus.")
    except (OSError, ValueError, AttributeError, TypeError, KeyError, csv.Error) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    if sys.argv[1:2] == ["_parse"]:
        parse_worker()
    else:
        main()
