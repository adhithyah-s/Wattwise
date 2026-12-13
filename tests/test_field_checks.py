"""Offline evidence checks. Synthetic inputs do not qualify as a field result."""
from datetime import timedelta
import unittest
from unittest.mock import Mock, patch

from backend.app import impact
from scripts import import_timetable as scan
from scripts.impact_sample import END, fixture
from scripts.score_pilot import review
from scripts.score_study import exact_rows, timings
from tests.test_timetable_import import entry


class Pilot(unittest.TestCase):
    def setUp(self):
        args = fixture(2, 1)
        args[3].pop()
        start = END - timedelta(hours=3)
        self.pairs = [dict(room="R001", control="R002", decision_time=start.isoformat())]
        self.readings = []
        for i in range(13):
            for room, base, after in [("R001", 2.2, .2), ("R002", 3, 2)]:
                self.readings.append(dict(room=room, kw=str(after if i else base),
                                          interval_end=(start+timedelta(minutes=15*i)).isoformat(),
                                          occupants="0", scheduled="0",
                                          intervention=str(int(room=="R001" and i>0))))
        args[2]["readings"] = self.readings
        self.report = impact.identify(impact.calculate(*args))

    def evaluate(self):
        return review(self.report, self.readings, self.pairs)

    def test_adjusted_and_rebound_never_certified(self):
        result = self.evaluate()
        self.assertEqual((result["adjusted_kwh"], result["status"], result["verified"]),
                         (3, "review_required", False))
        for r in self.readings[3::2]:
            r["kw"] = "0"
        self.assertEqual(self.evaluate()["adjusted_kwh"], -3)

    def test_scheduled_occupied_or_missing_control_fails_closed(self):
        for field in ("occupants", "scheduled", "intervention"):
            with patch.dict(self.readings[-1], {field: "1"}):
                self.assertIsNone(self.evaluate()["adjusted_kwh"])
        self.readings.pop()
        self.assertEqual(self.evaluate()["status"], "incomplete")
        self.readings.pop()
        self.assertEqual(self.evaluate()["status"], "mismatch")

    def test_rejects_missing_and_self_matching_controls(self):
        self.pairs[0]["control"] = "R001"
        with self.assertRaises(ValueError):
            self.evaluate()
        self.pairs.clear()
        with self.assertRaises(ValueError):
            self.evaluate()


class FieldStudy(unittest.TestCase):
    def setUp(self):
        self.runs = [dict(operator=str(i), version=v, order=1 + ((i+j)%2), seconds=sec,
                          completed="1", corrections="0", help_requests="0")
                     for i in range(5) for j, (v, sec) in enumerate([("existing",100), ("revised",70)])]

    def test_balanced_and_incomplete(self):
        result = timings(self.runs)
        self.assertTrue(result["target_met"])
        self.assertEqual(result["median_reduction_pct"], 30)
        self.runs[1]["completed"] = "0"
        self.runs[3]["help_requests"] = "1"
        self.assertFalse(timings(self.runs)["target_met"])

    def test_invalid_study(self):
        for rows in ([], self.runs[:-1], self.runs*2):
            with self.assertRaises(ValueError):
                timings(rows)
        self.runs[0]["seconds"] = "nan"
        with self.assertRaises(ValueError):
            timings(self.runs)

    def test_exact_multiplicity(self):
        result = exact_rows([entry(), entry(room="B")], [entry(), entry(), entry()])
        self.assertEqual(result["exact"], 1)
        self.assertEqual(result["recall"], .5)
        self.assertFalse(result["target_met"])

    def test_clock_recovery_preserves_unknown_room(self):
        image = Mock(width=800, height=1000)
        image.resize.return_value = Mock(width=600, height=1000)
        original, corrected = entry(end=""), entry(room="I-ABOI")
        corrected["method"] = "Windows OCR"
        with patch.object(scan, "ocr_words", return_value=[]), patch.object(
                scan, "extract_list", side_effect=[([original],0), ([corrected],0)]):
            rows, skipped, warning = scan._read_scan(image, 1, 600, 800)
        self.assertTrue(warning)
        self.assertEqual(skipped, 0)
        scan.preview(rows, [], "fixture", ({"LAB01"}, [], 1))
        self.assertEqual(rows[0]["room"], "I-ABOI")
        self.assertEqual(rows[0]["room_suggestions"], ["LAB01"])
        self.assertIn("unknown room", rows[0]["issues"])
