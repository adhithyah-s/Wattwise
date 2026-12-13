"""Create or score fresh raster-only timetable fixtures. No campus files required."""
import argparse
import csv
from io import BytesIO
import json
from pathlib import Path
import random

from scripts.score_study import score_pdf

COLUMNS = ("room", "weekday", "start", "end", "subject")
DAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday")
SUBJECTS = ("Control Systems", "Algorithms", "Design", "Robotics", "Data Science", "Physics")
FAMILIES = ("LAB", "CS", "ENG", "R")
# The inventory is fixed independently of which rooms are sampled.
ROOMS = {f"{prefix}{number:03}" for prefix in FAMILIES for number in range(100, 200)}
LAYOUTS = (
    ("Helvetica", 12, 180), ("Times-Roman", 13, 150),
    ("Helvetica-Bold", 11, 144), ("Courier", 12, 180),
    ("Helvetica", 10, 110), ("Times-Bold", 12, 130),
    ("Courier-Bold", 11, 150), ("Helvetica", 13, 180),
)


def create(directory, seed):
    import pdfplumber
    from reportlab.pdfgen.canvas import Canvas
    from reportlab.lib.utils import ImageReader

    directory.mkdir(parents=True, exist_ok=False)
    rng = random.Random(seed)
    for n, (font, size, dpi) in enumerate(LAYOUTS):
        prefix = FAMILIES[n % len(FAMILIES)]
        rows = []
        for room in rng.sample(sorted(r for r in ROOMS if r.startswith(prefix)), 6):
            for day in DAYS:
                start = rng.randrange(8, 16)
                rows.append((room, day, f"{start:02}:00", f"{start+1:02}:00", rng.choice(SUBJECTS)))
        name = directory / f"scan{n}"
        with name.with_suffix(".csv").open("x", encoding="utf8", newline="") as output:
            csv.writer(output).writerows([COLUMNS, *rows])
        buffer = BytesIO()
        page = Canvas(buffer, pagesize=(612, 792), invariant=True)
        page.setFont(font, size)
        for i, row in enumerate([tuple(c.title() for c in COLUMNS), *rows]):
            for x, value in zip((36, 143, 278, 360, 436), row, strict=True):
                page.drawString(x, 754-23*i, value)
        page.save()
        with pdfplumber.open(buffer) as doc:
            raster = doc.pages[0].to_image(resolution=dpi).original
            rotated = n == 7
            scan = Canvas(str(name.with_suffix(".pdf")), pagesize=(792, 612) if rotated else (612, 792),
                          invariant=True)
            if rotated:
                scan.translate(792, 0)
                scan.rotate(90)
            scan.drawImage(ImageReader(raster), 0, 0, width=612, height=792)
            scan.save()


def benchmark(directory):
    scores = []
    for n in range(len(LAYOUTS)):
        name = directory / f"scan{n}"
        with name.with_suffix(".csv").open(encoding="utf8", newline="") as src:
            truth = list(csv.DictReader(src))
        try:
            result = score_pdf(name.with_suffix(".pdf").read_bytes(), truth, rooms=ROOMS)
            if set(result["methods"]) != {"Windows OCR"}:
                raise ValueError("Expected only Windows OCR.")
        except ValueError as exc:
            # Failed documents still count against recall and the overall gate.
            result = dict(expected=len(truth), extracted=0, exact=0, raw_ocr={"exact": 0}, error=str(exc))
        scores.append(result)
    total = {k: sum(r[k] for r in scores) for k in ("expected", "extracted", "exact")}
    precision = total["exact"] / max(1, total["extracted"])
    recall = total["exact"] / total["expected"]
    return dict(**total, precision=precision, recall=recall, raw_exact=sum(r["raw_ocr"]["exact"] for r in scores),
                target_met=precision >= .95 and recall >= .90 and not any("error" in r for r in scores),
                synthetic=True, documents=scores)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--create", type=int, metavar="SEED")
    args = parser.parse_args()
    if args.create is not None:
        create(args.directory, args.create)
    else:
        result = benchmark(args.directory)
        print(json.dumps(result, indent=2))
        raise SystemExit(0 if result["target_met"] else 1)
