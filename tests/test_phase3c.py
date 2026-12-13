"""Tests for the field evidence gate, Windows OCR review and opt-in storage."""
from datetime import datetime, timedelta, timezone
import os
import unittest
from unittest.mock import patch, Mock
from zoneinfo import ZoneInfo

from backend.app import field_validation as field, postgres, prospective
from scripts import import_timetable as scan
from tests.test_timetable_import import entry, words
from tests.test_phase3b import Local
from tests.test_weather_trial import archive
from scripts.impact_sample import END


def device(start, count):
    for i in range(1, count+1):
        stamp = (start + i*field.STEP).isoformat()
        yield stamp, 0.0, stamp


class Coverage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.zone = ZoneInfo("Asia/Kolkata")
        cls.bounds = field.bounds(END + prospective.GRACE, cls.zone)
        cls.rows = list(device(END-36*field.DAY, 36*96))
        cls.archive = archive(40)

    def test_complete_history_does_not_promote(self):
        result = field.evaluate(self.bounds, self.rows, self.archive)
        self.assertEqual(result["paired_input_days"], 28)
        self.assertTrue(result["inputs_ready"])
        self.assertFalse(result["forecast_validated"] or result["auto_promote"])

    def test_missing_late_early_and_nonfinite(self):
        rows = self.rows[:-1]
        stamp = rows[-2][0]
        rows[-2] = (stamp, 1, (END+prospective.GRACE+field.STEP).isoformat())
        rows[-3] = (rows[-3][0], 1, rows[-4][0])
        rows[-4] = (rows[-4][0], float("nan"), rows[-4][0])
        result = field.evaluate(self.bounds, rows, self.archive)
        self.assertEqual(result["meter_days"], 27)
        day = result["days"][-1]
        self.assertEqual(day["late"], [stamp])
        self.assertEqual(len(day["missing"]), 3)
        self.assertFalse(result["inputs_ready"])

    def test_duplicate_and_invalid_boundary(self):
        with self.assertRaises(ValueError):
            field.evaluate(self.bounds, self.rows[:2]*2, [])
        with self.assertRaises(ValueError):
            field.bounds(datetime(2026, 1, 1), self.zone)
        with self.assertRaises(ValueError):
            field.evaluate(self.bounds[:-1], self.rows, [])

    def test_after_issue_weather_cannot_supply_missing_hour(self):
        issue = self.bounds[-2]
        history = [(t, hours) for t, hours in self.archive if t > issue]
        result = field.evaluate(self.bounds, self.rows, history)
        self.assertEqual(result["weather_days"], 0)
        self.assertEqual(result["meter_days"], 28)
        self.assertEqual(len(result["days"][-1]["missing_weather"]), 96)

    def test_insufficient_training_and_weekly_lags(self):
        result = field.evaluate(self.bounds, self.rows[-28*96:], self.archive)
        self.assertEqual(result["meter_days"], 28)
        self.assertEqual(result["paired_input_days"], 21)
        self.assertFalse(result["days"][0]["history_complete"])

    def test_settlement_and_clock_change(self):
        self.assertEqual(field.bounds(END+timedelta(minutes=59), self.zone)[-1], END-field.DAY)
        bounds = field.bounds(datetime(2026, 11, 8, 10, tzinfo=timezone.utc), ZoneInfo("America/New_York"))
        result = field.evaluate(bounds, [], [])
        self.assertEqual(sum(d.get("reason") == "nonstandard_day" for d in result["days"]), 1)


class CampusCheck(Local):
    def test_scoped_room_no_csv_substitution(self):
        path = "/api/impact/trials/readiness"
        report = self.api.get(path+"?room=R001").raise_for_status().json()
        self.assertEqual((report["meter_days"], report["weather_days"]), (0,0))
        self.assertEqual(sum(len(d["missing"]) for d in report["days"]), 2688)
        self.assertEqual(self.api.get(path+"?room=R002").status_code, 404)
        self.assertEqual(self.api.get("/api/impact/trials").json(), [])
        self.api.post("/api/auth/logout")
        self.assertEqual(self.api.get(path+"?room=R001").status_code, 401)


class ScanCorrections(unittest.TestCase):
    def scan(self, code, **kwargs):
        item = entry(room=code)
        item.update(method="Windows OCR", **kwargs)
        return item

    def test_two_distinct_anchors_and_review(self):
        rooms = {"LAB01", "LAB02", "LAB03"}
        rows = [self.scan("LAB01"), self.scan("LAB01"), self.scan("I-ABO3")]
        self.assertEqual(scan.correct_scan_rooms(rows, rooms), 0)
        rows.append(self.scan("LAB02"))
        review = scan.preview(rows, [], "fixture", (rooms, [], "one"))
        self.assertEqual(rows[2]["room"], "LAB03")
        self.assertEqual(rows[2]["ocr_original"], "I-ABO3")
        self.assertEqual(rows[2]["decision"], "review")
        self.assertTrue(review["warnings"])
        self.assertEqual(scan.correct_scan_rooms(rows, rooms), 0)

    def test_multiple_families_and_conflicting_rooms(self):
        rooms = {"CS101", "CS102", "CS103", "CS104", "LAB103"}
        rows = [self.scan(code) for code in ("CS101", "CS102", "LABIO3", "cs 103")]
        rows.append(self.scan("CSIO3", ocr_room_readings=["CS104"]))
        self.assertEqual(scan.correct_scan_rooms(rows, rooms), 1)
        self.assertEqual([r["room"] for r in rows[2:]], ["LABIO3", "CS103", "CSIO3"])

    def test_cannot_invent_room_from_alternative(self):
        rows = [self.scan(code) for code in ("R101", "R102", "R103")]
        rows.append(self.scan("unknown", ocr_room_readings=["R104"]))
        self.assertEqual(scan.correct_scan_rooms(rows, {"R101", "R102", "R103", "R104"}), 0)

    def test_clock_and_split_heading_ocr_only(self):
        header = words([(10, "Room"), (100, "Weekday"), (200, "Start"), (300, "End"),
                        (400, "Subj"), (415, "ec"), (423, "t")], 15)
        line = words([(10, "LAB01"), (100, "Fri day"), (200, "0800"),
                      (300, "09.00"), (400, "English")], 50)
        row = scan.extract_list(header+line, 1, "Windows OCR")[0][0]
        self.assertEqual((row["weekday"], row["start"], row["end"]), ("Friday", "08:00", "09:00"))
        self.assertEqual(row["ocr_fields_original"]["start"], "0800")
        self.assertEqual(scan.normalize({"start":"0800"})["start"], "0800")

    def test_disagreeing_periods_or_shifted_rows_not_combined(self):
        image = Mock(width=800, height=1000)
        image.resize.return_value = image
        primary = self.scan("R101", start="")
        other = self.scan("R101", cell=[10,120,90,150])
        with patch.object(scan, "ocr_words", return_value=[]), patch.object(
                scan, "extract_list", side_effect=[([other],0), ([primary, self.scan("R103")],0)]):
            result = scan._read_scan(image, 1, 600, 800)[0]
        self.assertEqual(result[0]["start"], "")

    def test_large_campus_roster(self):
        codes = {f"R{i:04}" for i in range(3000)}
        rows = [self.scan(k.replace("0", "O")) for k in sorted(codes)]
        count = scan.correct_scan_rooms(rows, codes)
        self.assertEqual(count, sum("0" in k for k in codes))
        self.assertEqual([r["room"] for r in rows], sorted(codes))
        self.assertTrue(all(r["decision"] == "review" for r in rows))


class PostgreSQL(unittest.TestCase):
    def test_row_interface_and_hidden_sort_key(self):
        cursor = Mock(description=[Mock(), Mock(), Mock()])
        for item, key in zip(cursor.description, ("id", "rowid", "campus")):
            item.name = key
        record = postgres._rows(cursor)(["sample", 2, "A"])
        self.assertEqual(record[0], record["id"])
        self.assertEqual(tuple(record), ("sample","A"))
        self.assertEqual(dict(record), {"id":"sample","campus":"A"})

    def test_application_bound_parameters(self):
        conn = Mock()
        db = postgres.Database(conn)
        db.execute("INSERT OR IGNORE INTO savings VALUES (?,?,?,?,?)", ("a?","b","c",1,2))
        conn.execute.assert_called_once_with("INSERT INTO savings VALUES (%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING",
                                             ("a?", "b", "c", 1, 2))
