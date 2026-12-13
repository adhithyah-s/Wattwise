"""Check all 120 text column orderings, three fixed layouts and a merged timetable grid.

Run separately from the app tests in an environment with reportlab and pdfplumber.
No source documents, account setup or network connection are needed.
"""
import io
from collections import Counter
from itertools import permutations

from reportlab.pdfgen.canvas import Canvas
from scripts import import_timetable as timetable

COLUMNS = ("room", "weekday", "start", "end", "subject")
ORDERINGS = ((0, 1, 2, 3, 4), (1, 3, 4, 2, 0), (4, 1, 0, 2, 3))


def table_pdf(index, order=None):
    buf = io.BytesIO()
    c = Canvas(buf, pagesize=(610, 840))
    positions = (30, 150, 265, 350, 455) if order is None else (25, 140, 255, 370, 485)
    order = order or ORDERINGS[index]
    first_hour = 8 + 2 * index
    rows = [(f"LAB{n:02d}", weekday, f"{first_hour:02d}:00", f"{first_hour+1:02d}:00", subject)
            for n in range(1, 11)
            for weekday, subject in zip(("Monday", "Tuesday", "Wednesday", "Thursday", "Friday"),
                                        ("Physics", "Maths", "Chemistry", "Networks", "Data Science"))]
    for start in (0, 25):
        for line, row in enumerate([COLUMNS] + rows[start:start+25]):
            c.setFont("Helvetica-Bold" if line == 0 else "Helvetica", 13)
            for x, col in zip(positions, order):
                c.drawString(x, 800 - line * 28, row[col])
        c.showPage()
    c.save()
    return buf.getvalue(), rows


def grid_pdf():
    buf = io.BytesIO()
    c = Canvas(buf, pagesize=(630, 600))
    for y in (550, 510, 470, 430):
        c.line(20, y, 560, y)
    for x in (20, 140, 420, 560):
        c.line(x, 550, x, 430)
    c.line(280, 550, 280, 510)
    c.line(280, 470, 280, 430)
    grid = [("Day", "09:00-10:00", "10:00-11:00", "11:00-12:00"),
            ("Mon", "Physics Lab", "", ""), ("Tue", "Biology", "Algebra", "Chemistry")]
    for i, row in enumerate(grid):
        for x, value in zip((25, 145, 285, 425), row):
            c.drawString(x, 525 - i * 40, value)
    c.save()
    return buf.getvalue(), [("LAB01", "Monday", "09:00", "11:00", "Physics Lab"),
                            ("LAB01", "Tuesday", "09:00", "10:00", "Biology"),
                            ("LAB01", "Tuesday", "10:00", "11:00", "Algebra"),
                            ("LAB01", "Tuesday", "11:00", "12:00", "Chemistry")]


def verify(data, expected, *, verbose=True):
    rows, warnings = timetable.extract_document(data, "LAB01")
    found = Counter(tuple(row[key] for key in COLUMNS) for row in rows)
    if warnings or found != Counter(expected):
        raise AssertionError("Extracted rows differ from the original timetable")
    if verbose:
        print(f"{len(rows)} of {len(expected)} rows matched exactly")


if __name__ == "__main__":
    for i in range(len(ORDERINGS)):
        verify(*table_pdf(i))
    verify(*grid_pdf())
    for i, order in enumerate(permutations(range(len(COLUMNS)))):
        verify(*table_pdf(i % 3, order), verbose=False)
    print("All 120 synthetic column orderings passed (6,000 rows).")
