"""The data quality page always has content: per-room simulated readings, and a sample device batch on request."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.app.main import app


class DataQualityPage(unittest.TestCase):
    def test_simulated_rooms_and_sample_batch(self):
        with tempfile.TemporaryDirectory() as temp, patch.dict(os.environ, WATTWISE_DB=str(Path(temp) / "dq.db")), TestClient(app) as api:
            login = api.post("/api/auth/login", json={"campus_id": "BMSIT-DEMO-ADMIN-01", "password": "WattWise-Demo-2026"})
            api.headers["X-CSRF-Token"] = login.json()["csrf"]
            report = api.get("/api/data-quality").json()
            rooms = report["simulation"]["rooms"]
            self.assertTrue(rooms and all(r["rows"] > 0 and r["missing_intervals"] == 0 for r in rooms))
            self.assertEqual(sum(r["rows"] for r in rooms), report["simulation"]["readings"])
            self.assertEqual(report["ingested"]["measurements"], 0)
            loaded = api.post("/api/data-quality/sample", json={}).json()
            self.assertEqual((loaded["accepted"], loaded["quarantined"]), (4, 3))
            again = api.post("/api/data-quality/sample", json={}).json()
            self.assertEqual(again["duplicates"] + again["accepted"], 4)
            report = api.get("/api/data-quality").json()
            self.assertGreaterEqual(report["ingested"]["measurements"], 4)
            self.assertGreaterEqual(len(report["ingested"]["recent_quarantine"]), 3)
            del api.headers["X-CSRF-Token"]
            self.assertEqual(api.post("/api/data-quality/sample", json={}).status_code, 403)
