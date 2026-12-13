"""Version 3.6: real meter end to end, time-of-day tariff, read-only question layer, retention, read rate limit."""
import sqlite3
import unittest
from datetime import datetime, timedelta
from unittest.mock import patch

from backend.app import ask, ingestion, main, real_meter, storage, tod
from backend.app.simulator import IST
from tests.test_improvements import Base


class RealMeterPipeline(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.db.executescript(storage.SCHEMA)

    def test_replay_maps_onto_same_weekday_and_never_past_the_clock(self):
        now = datetime(2026, 12, 10, 16, 30, tzinfo=IST)
        self.assertEqual(real_meter.to_real(now).weekday(), now.weekday())
        rows, summary = real_meter.ingest(self.db, now)
        self.assertTrue(rows and rows[-1][0] <= now)
        self.assertEqual(summary["rejected"], 0)
        again = real_meter.ingest(self.db, now)[1]
        self.assertEqual(again["accepted"], 0)
        self.assertEqual(again["duplicates"], summary["accepted"])

    def test_forecast_is_trained_only_on_the_past_and_beats_the_weekly_baseline(self):
        v = real_meter.view(self.db, datetime(2026, 12, 10, 16, 30, tzinfo=IST))
        ev = v["evaluation"]
        self.assertLess(ev["test_end"], v["forecast"]["points"][0]["time"])
        self.assertLess(ev["model_mae_kw"], ev["baseline_mae_kw"])
        self.assertGreaterEqual(ev["interval_coverage_80"], 0.75)
        self.assertEqual(len(v["forecast"]["points"]), 96)
        self.assertTrue(all(p["actual"] is None for p in v["forecast"]["points"] if p["time"] > "2026-12-10T16:30:00+05:30"))

    def test_after_hours_flag_and_plan(self):
        v = real_meter.view(self.db, datetime(2026, 12, 10, 20, 30, tzinfo=IST))
        self.assertTrue(v["flag"]["active"])
        self.assertGreater(v["plans"][1]["kwh_saved"], 0)
        self.assertIn("no saving is claimed", v["verification"])

    def test_validation_rejects_bad_rows(self):
        now = datetime(2026, 12, 10, 12, tzinfo=IST)
        self.assertIsNotNone(real_meter.validate(now + timedelta(minutes=7), 50, now))
        self.assertIsNotNone(real_meter.validate(now + timedelta(hours=1), 50, now))
        self.assertIsNotNone(real_meter.validate(now, 9999, now))
        self.assertIsNone(real_meter.validate(now, 50, now))


class TimeOfDay(unittest.TestCase):
    def test_peak_costs_more_than_night(self):
        self.assertGreater(tod.price(datetime(2026, 1, 1, 19)), tod.price(datetime(2026, 1, 1, 23)))
        self.assertGreater(tod.carbon(datetime(2026, 1, 1, 19)), tod.carbon(datetime(2026, 1, 1, 12)))
        self.assertAlmostEqual(tod.profile()["mean_kg_per_kwh"], 0.727, delta=0.01)


class Api(Base):
    def test_new_endpoints_require_login(self):
        for path in ("/api/real-meter", "/api/tod", "/api/ask?q=peak"):
            self.assertEqual(self.api.get(path).status_code, 401, path)

    def test_ask_answers_from_stored_numbers_and_refuses_to_guess(self):
        self.login()
        a = self.api.get("/api/ask", params={"q": "Which room wasted the most this week?"}).json()
        self.assertTrue(a["supported"])
        self.assertIn("kWh", a["answer"])
        b = self.api.get("/api/ask", params={"q": "write me a poem"}).json()
        self.assertFalse(b["supported"])
        self.assertEqual(b["suggestions"], ask.QUESTIONS)
        for q in ask.QUESTIONS:
            self.assertTrue(self.api.get("/api/ask", params={"q": q}).json()["supported"], q)

    def test_recommendation_carries_time_of_day_value(self):
        self.login()
        o = self.api.get("/api/overview").json()
        self.api.post("/api/simulation/jump", json={"run": o["run"], "clock": o["clock"], "until": "16:30"})
        rec = self.api.get("/api/optimization").json()["pending"][0]
        detail = self.api.get(f"/api/recommendations/{rec['id']}").json()
        shut = next(p for p in detail["plans"] if p["action"] == "Shut down now")
        self.assertEqual(shut["kwh"], 0.8)  # worked numbers unchanged
        self.assertIn("inr", shut["tod"])

    def test_real_meter_stream_endpoint_is_idempotent(self):
        self.login()
        t = (datetime.now(IST) - timedelta(days=1)).replace(minute=0, second=0, microsecond=0).isoformat()
        r1 = self.api.post("/api/ingest/real-meter", json={"readings": [{"interval_end": t, "kw": 60.5}]}).json()
        r2 = self.api.post("/api/ingest/real-meter", json={"readings": [{"interval_end": t, "kw": 60.5}, {"interval_end": t, "kw": 70}]}).json()
        self.assertEqual(r1["accepted"], 1)
        self.assertEqual((r2["duplicates"], r2["rejected"]), (1, 1))

    def test_read_rate_limit(self):
        self.login()
        with patch.object(main, "READ_LIMIT", 3):
            main._reads.clear()
            codes = [self.api.get("/api/tod").status_code for _ in range(5)]
            main._reads.clear()
        self.assertEqual(codes[:3], [200, 200, 200])
        self.assertEqual(codes[-1], 429)


class Retention(unittest.TestCase):
    def test_old_readings_are_purged(self):
        db = sqlite3.connect(":memory:")
        db.executescript(storage.SCHEMA)
        now = datetime(2026, 12, 10, 12, tzinfo=IST)
        db.execute("INSERT INTO measurements VALUES ('lab-a', ?, 1, 0, NULL, 's', ?)", ((now - timedelta(days=500)).isoformat(), now.isoformat()))
        db.execute("INSERT INTO measurements VALUES ('lab-a', ?, 1, 0, NULL, 's', ?)", ((now - timedelta(days=5)).isoformat(), now.isoformat()))
        out = ingestion.purge(db, now, 400)
        self.assertEqual(out["removed"], 1)
        self.assertEqual(db.execute("SELECT COUNT(*) FROM measurements").fetchone()[0], 1)


if __name__ == "__main__":
    unittest.main()
