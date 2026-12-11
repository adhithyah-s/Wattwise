"""Tests for the review fixes: cost and CO2, planner trade-offs, forecast evaluation, ingestion, hardening."""
import os
import random
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.app import config, planner
from backend.app.main import app

ADMIN = {"campus_id": "BMSIT-DEMO-ADMIN-01", "password": "WattWise-Demo-2026"}
DEVICE = {"X-Device-Key": "demo-esp32-lab-a-key-2026"}


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = str(Path(tmp.name) / "demo.db")
        self.enterContext(patch.dict(os.environ, WATTWISE_DB=self.db))
        self.api = self.enterContext(TestClient(app))

    def login(self):
        r = self.api.post("/api/auth/login", json=ADMIN)
        self.assertEqual(r.status_code, 200, r.text)
        self.api.headers["X-CSRF-Token"] = r.json()["csrf"]


class Planner(unittest.TestCase):
    EQUIPMENT = [{"label": "Workstations", "current_kw": 2.0, "essential": False},
                 {"label": "Networking", "current_kw": 0.4, "essential": True}]

    def test_worked_numbers_unchanged(self):
        plans = planner.compare(self.EQUIPMENT, self.EQUIPMENT[0], 2.0, 0.03)
        self.assertEqual({p["action"]: p["kwh"] for p in plans}, {"Shut down now": 0.8, "Defer 15 min": 1.3, "Keep running": 4.8})
        self.assertEqual(plans[0]["action"], "Shut down now")
        self.assertEqual(plans[0]["impact"], config.impact(4.0))

    def test_every_plan_can_win(self):
        winners = {row["selected"] for row in planner.sensitivity(self.EQUIPMENT, self.EQUIPMENT[0], 2.0, 0.03)}
        self.assertEqual(winners, {"Shut down now", "Defer 15 min", "Keep running"})

    def test_property_selection_is_minimum_and_savings_non_negative(self):
        rng = random.Random(7)
        for _ in range(300):
            device_kw, other = rng.uniform(0.1, 6), rng.uniform(0, 4)
            equipment = [{"label": "D", "current_kw": device_kw, "essential": False},
                         {"label": "E", "current_kw": other, "essential": True}]
            hours = rng.choice([0.5, 1, 1.5, 2, 3])
            plans = planner.compare(equipment, equipment[0], hours, rng.random(), rng.choice([None, rng.random()]))
            self.assertTrue(all(p["saving"] >= 0 for p in plans))
            self.assertTrue(all(p["expected_kwh"] >= other * hours - 1e-3 for p in plans))  # essential load always kept
            self.assertEqual(plans[0]["expected_cost_inr"], min(p["expected_cost_inr"] for p in plans))
            keep = next(p for p in plans if p["action"] == "Keep running")
            self.assertEqual(keep["p_disrupt"], 0)


class Api(Base):
    def setUp(self):
        super().setUp()
        self.login()

    def test_cost_and_co2_everywhere(self):
        o = self.api.get("/api/overview").json()
        for key in ("estimated", "saved", "energy_today"):
            self.assertEqual(set(o[key]), {"kwh", "inr", "co2_kg"})
        ex = o["extrapolation"]
        self.assertGreater(ex["teaching_days_per_semester"], 50)
        self.assertGreater(ex["total"]["inr"], 0)
        self.assertTrue(ex["assumptions"])

    def test_forecast_evaluation_reports_cv_and_intervals(self):
        f = self.api.get("/api/forecasting?room=lab-a").json()
        room = f["evaluation"]["rooms"]["lab-a"]
        self.assertEqual(len(room["folds"]), 3)
        for fold in room["folds"]:
            self.assertLess(fold["test_from"], fold["test_through"])
        self.assertIsNotNone(room["model_cv_rmse"])
        self.assertTrue(0.5 < room["interval_coverage_80"] <= 1)
        band = [p for p in f["series"] if "lo" in p]
        self.assertEqual(len(band), 96)
        self.assertTrue(all(p["lo"] <= p["predicted"] <= p["hi"] for p in band))
        self.assertIn("synthetic", f["evaluation"]["data_note"])

    def test_no_leakage_from_observed_data(self):
        """Observed occupancy and weather, and any reading after the issue time, must not change the forecast."""
        from datetime import datetime, timedelta
        from backend.app import forecasting
        from backend.app.storage import transaction
        o = self.api.get("/api/overview").json()
        now = datetime.fromisoformat(o["clock"])
        targets = [now + forecasting.STEP * n for n in range(1, 97)]
        with transaction(True) as db:
            before, _, _ = forecasting.predict(db, o["run"], "lab-a", targets)
            db.execute("UPDATE readings SET occupants=99, temperature=99 WHERE run=?", (o["run"],))
            for t in targets:  # pretend the future has already been metered, with absurd values
                db.execute("INSERT INTO readings VALUES (?,?,?,?,?,?,?)", (o["run"], "lab-a", t.isoformat(), 50.0, 30, 45.0, "complete"))
            after, _, _ = forecasting.predict(db, o["run"], "lab-a", targets)
        self.assertEqual(before, after)

    def test_security_headers(self):
        r = self.api.get("/api/overview")
        self.assertIn("frame-ancestors 'none'", r.headers["content-security-policy"])
        self.assertEqual(r.headers["x-content-type-options"], "nosniff")
        self.assertEqual(r.headers["cache-control"], "no-store")


class Ingestion(Base):
    ROW = {"room": "lab-a", "interval_end": "2026-12-01T17:15:00+05:30", "kw": 2.41, "occupants": 0, "temperature_c": 26.5}

    def post(self, rows, headers=DEVICE):
        return self.api.post("/api/ingest/readings", json={"readings": rows}, headers=headers)

    def test_device_ingest_is_idempotent_and_validated(self):
        first = self.post([self.ROW]).json()
        self.assertEqual((first["accepted"], first["duplicates"]), (1, 0))
        again = self.post([self.ROW]).json()
        self.assertEqual((again["accepted"], again["duplicates"]), (0, 1))
        conflict = self.post([{**self.ROW, "kw": 1.0}]).json()
        self.assertEqual(conflict["quarantined"], 1)
        bad = self.post([{**self.ROW, "interval_end": "2026-12-01T17:10:00+05:30"},
                         {**self.ROW, "interval_end": "2026-12-01T17:30:00"},
                         {**self.ROW, "kw": -1}, {**self.ROW, "room": "server-c"},
                         {**self.ROW, "mac_address": "aa:bb:cc:dd:ee:ff"}]).json()
        self.assertEqual(bad["quarantined"], 5)
        self.assertTrue(any("aggregate" in r for r in bad["reasons"]))
        self.assertTrue(any("registered" in r for r in bad["reasons"]))

    def test_csv_and_auth(self):
        csv = "room,interval_end,kw,occupants\nlab-a,2026-12-01T17:30:00+05:30,2.4,0\nlab-a,2026-12-01T17:45:00+05:30,0.4,0\n"
        r = self.api.post("/api/ingest/readings", content=csv, headers={**DEVICE, "Content-Type": "text/csv"})
        self.assertEqual(r.json()["accepted"], 2)
        self.assertEqual(self.post([self.ROW], headers={}).status_code, 401)
        self.assertEqual(self.post([self.ROW], headers={"X-Device-Key": "wrong"}).status_code, 401)
        self.login()
        report = self.api.get("/api/data-quality").json()
        self.assertEqual(report["ingested"]["measurements"], 2)

    def test_throttle_survives_restart(self):
        for _ in range(5):
            self.api.post("/api/auth/login", json={**ADMIN, "password": "nope"})
        with TestClient(app) as restarted:
            self.assertEqual(restarted.post("/api/auth/login", json=ADMIN).status_code, 429)


if __name__ == "__main__":
    unittest.main()
