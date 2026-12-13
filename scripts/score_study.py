"""Score first-use timings or exact timetable extractions against human reference rows."""
import argparse
from collections import Counter
import csv
import json
import math
from pathlib import Path
from statistics import median

from scripts import import_timetable


def timings(rows):
    people = {}
    for r in rows:
        code, version = r["operator"].strip(), r["version"]
        if not code or version not in ("existing", "revised") or r["completed"] not in ("0", "1"):
            raise ValueError("Supply a participant code, version, and completion flag.")
        observation = dict(order=int(r["order"]), seconds=float(r["seconds"]),
                           completed=int(r["completed"]), corrections=int(r["corrections"]),
                           help_requests=int(r["help_requests"]))
        if (observation["order"] not in (1, 2) or observation["seconds"] <= 0
                or not math.isfinite(observation["seconds"]) or observation["corrections"] < 0
                or observation["help_requests"] < 0 or version in people.setdefault(code, {})):
            raise ValueError("Invalid or duplicated study observation.")
        people[code][version] = observation
    if len(people) != 5:
        raise ValueError("This protocol requires five operators and both runs per operator.")
    first = []
    for p in people.values():
        if len(p) != 2 or {v["order"] for v in p.values()} != {1, 2}:
            raise ValueError("Each operator needs two different run positions.")
        first.append(p["existing"]["order"])
    if any(a == b for a, b in zip(first, first[1:])):
        raise ValueError("Alternate which version is attempted first in enrollment order.")
    def summary(key):
        runs = [p[key] for p in people.values()]
        return dict(completed=sum(x["completed"] for x in runs),
                    independent=sum(x["completed"] and not x["help_requests"] for x in runs),
                    corrections=sum(x["corrections"] for x in runs),
                    help_requests=sum(x["help_requests"] for x in runs))
    paired = [p for p in people.values() if all(r["completed"] for r in p.values())]
    old, new = summary("existing"), summary("revised")
    improvement = None
    if paired:
        for key, result in [("existing", old), ("revised", new)]:
            result["paired_median_seconds"] = median(p[key]["seconds"] for p in paired)
        improvement = 1 - new["paired_median_seconds"] / old["paired_median_seconds"]
    return dict(operators=len(people), paired=len(paired), existing=old, revised=new,
                median_reduction_pct=None if improvement is None else round(100 * improvement, 2),
                target_met=len(paired) >= 4 and new["independent"] >= 4 and improvement >= .30 - 1e-12)


def exact_rows(expected, found):
    def counts(rows):
        return Counter(tuple(import_timetable.normalize(r).values()) for r in rows)
    truth, extracted = counts(expected), counts(found)
    if not truth:
        raise ValueError("Expected independently transcribed rows.")
    correct = (truth & extracted).total()
    precision = correct / extracted.total() if extracted else 0
    recall = correct / truth.total()
    return dict(expected=truth.total(), extracted=extracted.total(), exact=correct,
                precision=precision, recall=recall, target_met=precision >= .95 and recall >= .90)


def score_pdf(raw, expected, room="", rooms=()):
    if import_timetable.sha(raw) in import_timetable.KNOWN:
        raise ValueError("An existing transcription cannot be counted as new OCR evidence.")
    rows, warnings = import_timetable.extract_document(raw, room)
    raw_score = exact_rows(expected, rows)
    corrections = import_timetable.correct_scan_rooms(rows, rooms)
    return dict(**exact_rows(expected, rows), raw_ocr=raw_score, corrections=corrections, methods=dict(Counter(r["method"] for r in rows)),
                page_warnings=len(warnings))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference", type=Path)
    parser.add_argument("--pdf", type=Path)
    parser.add_argument("--room", default="")
    parser.add_argument("--rooms", type=Path, help="Independent campus rooms CSV")
    args = parser.parse_args()
    try:
        with args.reference.open(encoding="utf-8-sig", newline="") as f:
            rows = list(csv.DictReader(f))
        rooms = set()
        if args.rooms:
            with args.rooms.open(encoding="utf-8-sig", newline="") as f:
                rooms = {r["room"].strip() for r in csv.DictReader(f)}
        result = score_pdf(args.pdf.read_bytes(), rows, args.room, rooms) if args.pdf else timings(rows)
    except (OSError, ValueError, KeyError, TypeError, csv.Error, ImportError) as exc:
        parser.error(f"Cannot score study. {exc}")
    print(json.dumps(result, indent=2))
    return 0 if result["target_met"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
