"""Issue-time isolation for the offline candidate. All weather inputs are synthetic."""
from datetime import timedelta
import sqlite3
import unittest
from unittest.mock import patch

from backend.app import account_model, accounts, live, weather_model as wm
from scripts.impact_sample import fixture, END


def archive(days=10):
    result = []
    for i in reversed(range(24 * days + 1)):
        issue = END - timedelta(hours=i)
        hour = issue.replace(minute=0)
        result.append((issue, {(hour + timedelta(hours=j)).isoformat(): 20 + j % 6 for j in range(25)}))
    return result


class WeatherTrial(unittest.TestCase):
    def setUp(self):
        self.tables = fixture(1, 5)[2]
        self.inputs = (("local-test", 1), self.tables, "R001", accounts.campus_zone("Asia/Kolkata"))

    def test_archive_scope_celsius_and_retention(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        current = END.replace(minute=0)
        payload = dict(time=[(current + timedelta(hours=i)).timestamp() for i in range(25)],
                       temperature_2m=[18.5] * 25)
        wm.capture(db, "city", END, payload)
        wm.capture(db, "city", END, payload)
        self.assertEqual(len(wm.archive(db, "city")), 1)
        self.assertEqual(wm.archive(db, "other"), [])
        row = db.execute("SELECT * FROM forecast_archive").fetchone()
        self.assertEqual(row[2:5], ("Open-Meteo", "C", "complete"))
        self.assertNotIn("city", str(row))
        payload["temperature_2m"][1] = float("nan")
        wm.capture(db, "other", END + timedelta(days=91),
                   dict(time=[(current + timedelta(days=91)).timestamp()], temperature_2m=[30]))
        self.assertEqual(wm.archive(db, "city"), [])

    def test_no_leakage_revisions_cache_and_96_targets(self):
        history = archive()
        a = wm.compare(*self.inputs, history)
        self.assertEqual(len(a["baseline"]), 96)
        self.assertEqual(len(a["candidate"]), 96)
        self.assertEqual(a["issued"], END.isoformat())
        self.assertEqual(a, wm.compare(*self.inputs, history + [(END + wm.STEP, {})]))
        original = dict(history[-1][1])
        for k in original:
            history[-1][1][k] += 5
        b = wm.compare(*self.inputs, history)
        self.assertNotEqual(a["digest"], b["digest"])
        self.assertEqual(a["baseline"], b["baseline"])
        self.tables["readings"].insert(0, dict(room="R001", interval_end=(END + wm.STEP).isoformat(), kw="9999"))
        self.assertEqual(b, wm.compare(*self.inputs, history, issue=END))

    def test_stale_gaps_short_archive_model_failure(self):
        history = archive()
        good = wm.compare(*self.inputs, history)
        for bad in ([], history[:-3], history[-1:], history + [(END, {})]):
            result = wm.compare(*self.inputs, bad)
            self.assertEqual((result["baseline"], result["issued"]), (good["baseline"], good["issued"]))
            self.assertIsNone(result["candidate"])
        real = account_model.forecast
        def fail(*args, **kwargs):
            if kwargs:
                raise RuntimeError("experimental failure")
            return real(*args)
        with patch.object(account_model, "forecast", fail):
            result = wm.compare(*self.inputs, history)
            self.assertEqual(result["baseline"], good["baseline"])
            self.assertIsNone(result["candidate"])

    def test_holdout_coverage_and_missing_day(self):
        tables = fixture(1, 39)[2]
        issues = [END - timedelta(days=i) for i in range(28, 0, -1)]
        result = wm.evaluation(tables, "R001", self.inputs[3], archive(40), issues)
        self.assertEqual(result["paired_final_days"], 28)
        self.assertEqual(set(result["final_coverage"].values()), {28})
        self.assertEqual(len(result["days"]), 28)
        self.assertEqual(len(result["scores"]["baseline"]), 4)
        with self.assertRaises(ValueError):
            wm.evaluation(tables, "R001", self.inputs[3], [], [issues[0], issues[2]])
        short = wm.evaluation(tables, "R001", self.inputs[3], [], issues[-1:])
        self.assertFalse(short["meets_threshold"])
        self.assertEqual(short["paired_final_days"], 0)
        self.assertEqual(wm.metrics([1, 3], [2, 2]), dict(mae_kw=1, peak_error_kw=1, bias_kw=0, energy_error_kwh=0))
