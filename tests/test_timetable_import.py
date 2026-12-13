"""Tests for the review and export boundaries, independent of optional PDF packages."""
import csv
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import import_timetable as timetables


ROOMS = "room,name,type,capacity\nLAB01,Testing,Lab,42\n"
EXISTING = "room,weekday,start,end,subject\nLAB01,Monday,08:00,09:00,English\n"


def entry(**updates):
    source = dict(room="LAB01", weekday="Mon", start="9:00", end="10:00", subject="Maths")
    return timetables.candidate({**source, **updates}, 1, [10, 11, 90, 91], "text row")


def words(line, y):
    return [{"text": v, "top": y, "bottom": y + 10, "x0": x, "x1": x + len(v) * 4}
            for x, v in line]


class TimetableImport(unittest.TestCase):
    def setUp(self):
        self.campus = timetables.campus_snapshot(ROOMS, EXISTING)

    def preview(self, *rows):
        return timetables.preview(list(rows), [], "fixture", self.campus)

    def export(self, review):
        return list(csv.DictReader(io.StringIO(timetables.export_csv(review, self.campus))))

    def test_ocr_space_tolerance_no_guessing_rooms_or_discarded_headers(self):
        header = words([(10, "room"), (100, "weekday"), (200, "sta"), (215, "rt"),
                        (300, "end"), (400, "subject")], 20)
        line = words([(10, "LABOI"), (100, "Monday"), (200, "09:00"), (300, "1"),
                      (310, "0:00"), (400, "Physics")], 50)
        rows, skipped = timetables.extract_list(header + line + words([(20, "footer")], 100), 1, "Windows OCR")
        self.assertEqual(skipped, 1)
        self.assertEqual(rows[0]["end"], "10:00")
        review = timetables.preview(rows, ["one skipped"], "fixture", self.campus)
        self.assertIn("unknown room", rows[0]["issues"])
        self.assertEqual(rows[0]["room_suggestions"], ["LAB01"])
        self.assertEqual(rows[0]["room"], "LABOI")
        rows[0]["decision"] = "accept"
        with self.assertRaisesRegex(ValueError, "warnings"):
            self.export(review)
        review["warnings_reviewed"] = True
        with self.assertRaisesRegex(ValueError, "unknown room"):
            self.export(review)
        rows[0]["room"] = "LAB01"
        self.assertEqual(self.export(review)[-1]["room"], "LAB01")

    def test_ambiguous_ocr_matches_remain_blocked(self):
        campus = timetables.campus_snapshot(ROOMS + "LAB0I,Lab two,Lab,20\n", EXISTING)
        text, scan = entry(room="LABOI"), entry(room="LABOI")
        scan["method"] = "Windows OCR"
        review = timetables.preview([text, scan], [], "pdf", campus)
        self.assertNotIn("room_suggestions", text)
        self.assertEqual(scan["room_suggestions"], ["LAB01", "LAB0I"])
        self.assertEqual(scan["decision"], "review")
        text["decision"], scan["decision"] = "exclude", "accept"
        with self.assertRaisesRegex(ValueError, "unknown room"):
            timetables.export_csv(review, campus)
        scan["room"] = "LAB01"
        timetables.preview([scan], [], "pdf", campus)
        self.assertNotIn("room_suggestions", scan)

    def test_private_column_rejected(self):
        line = words([(10, "Room"), (100, "Day"), (200, "Start"), (300, "End"), (400, "Teacher")], 20)
        with self.assertRaisesRegex(ValueError, "unsupported"):
            timetables.extract_list(line, 1, "text row")

    def test_review_compulsory_and_exclusion_preserves_original(self):
        row = entry()
        review = self.preview(row)
        self.assertEqual(row["decision"], "review")
        with self.assertRaisesRegex(ValueError, "accept or exclude"):
            self.export(review)
        row["decision"] = "exclude"
        self.assertEqual([r["subject"] for r in self.export(review)], ["English"])

    def test_stale_inputs_fail_even_if_approval_is_recorded(self):
        row = entry()
        review = self.preview(row)
        row["decision"] = "accept"
        for room_file, previous in [(ROOMS, ""), (ROOMS.replace("42", "43"), EXISTING)]:
            with self.assertRaisesRegex(ValueError, "changed"):
                timetables.export_csv(review, timetables.campus_snapshot(room_file, previous))

    def test_recheck_after_edits(self):
        for field, value in [("start", "10:00"), ("start", "08:45"), ("end", "26:00"),
                             ("weekday", "Notaday"), ("room", ""), ("effective_from", "2026-02-29"),
                             ("subject", "=1+1")]:
            with self.subTest(field=field):
                row = entry()
                review = self.preview(row)
                row.update(decision="accept", **{field: value})
                with self.assertRaises(ValueError):
                    self.export(review)

    def test_duplicate_rows_skipped_and_other_overlaps_blocked(self):
        one, same, other = entry(), entry(), entry(subject="Physics")
        review = self.preview(one, same, other)
        self.assertIn("duplicate", same["issues"])
        self.assertIn("room conflict", one["issues"])
        for row in review["rows"]:
            row["decision"] = "accept"
        with self.assertRaisesRegex(ValueError, "already in use"):
            self.export(review)
        other["decision"] = "exclude"
        merged = timetables.export_csv(review, self.campus)
        self.assertEqual(len(self.export(review)), 2)
        updated = timetables.campus_snapshot(ROOMS, merged)
        again = timetables.preview([one], [], "fixture", updated)
        self.assertEqual(one["issues"], ["already present"])
        self.assertEqual(timetables.export_csv(again, updated), merged)

    def test_reviewed_assets_are_labeled_and_unassigned_activities_stay_unassigned(self):
        sources = [timetables.reviewed_scan(kind) for kind in ["CSE", "EEE"]]
        self.assertEqual([len(rows) for rows in sources], [419, 26])
        rows = sum(sources, [])
        self.assertTrue(all(r["decision"] == "review" and r["method"] == "reviewed transcription" for r in rows))
        self.assertTrue(any(r.get("room_options") for r in rows))
        self.assertTrue(all(not r["room"] for r in rows if r.get("room_options") or "PLACEMENT" in r["subject"].upper()))

    def test_size_and_invalid_input_limits(self):
        for raw in (b"not a pdf", b"%PDF-" + b"." * timetables.MAX_BYTES):
            with self.assertRaisesRegex(ValueError, "10 MB"):
                timetables.extract_document(raw, "")

    def test_timeout_does_not_export_partial_data(self):
        with patch.object(timetables.subprocess, "run", side_effect=timetables.subprocess.TimeoutExpired("test", 90)):
            with self.assertRaisesRegex(ValueError, "timed out"):
                timetables.run_parser(b"", "")

    def test_cli_does_not_overwrite_target_or_input(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)
            (path / "rooms.csv").write_text(ROOMS, encoding="utf8")
            row = entry()
            review = timetables.preview([row], [], "fixture", timetables.campus_snapshot(ROOMS, ""))
            row["decision"] = "accept"
            (path / "review.json").write_text(json.dumps(review), encoding="utf8")
            args = ["import_timetable", "export", str(path / "review.json"), "--rooms", str(path / "rooms.csv"),
                    "--out", str(path / "accepted.csv")]
            with patch("sys.argv", args), patch("sys.stdout", io.StringIO()), patch("sys.stderr", io.StringIO()):
                timetables.main()
                with self.assertRaises(SystemExit):
                    timetables.main()
            self.assertEqual((path / "rooms.csv").read_text(), ROOMS)
            self.assertIn("LAB01,Monday,09:00,10:00", (path / "accepted.csv").read_text())
