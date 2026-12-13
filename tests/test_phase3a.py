"""Regression checks for peak experiments, durable reports and shared demo history."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

from backend.app import accounts, demo_sessions, impact, live, peak_trial, report_store, storage
from backend.app.account_model import STEP
from scripts.benchmark_impact import setup
from scripts.impact_sample import END
from tests.test_improvements import Base


class DailyPeak(unittest.TestCase):
    def test_no_future_input_and_no_incomplete_history(self):
        curve = [3] * 96
        issued = datetime(2026, 12, 14, tzinfo=timezone.utc)
        data = {issued - STEP*i: 15 if i % 96 == 47 else 2 for i in range(96*28)}
        def estimates():
            return peak_trial.candidates(data, issued, timezone.utc, curve)
        out, n = estimates()
        self.assertEqual(n, 20)
        self.assertEqual(out["median"], (48, 15))
        data[issued + STEP] = 1e6
        self.assertEqual((out, n), estimates())
        del data[issued - timedelta(days=3)]
        self.assertEqual(estimates()[1], 19)
        data.clear()
        self.assertEqual(estimates()[0], {"issued": (0, 3)})

    def test_windows_stay_in_horizon(self):
        for i in range(96):
            a, b = peak_trial.window(i)
            self.assertTrue(0 <= a <= i < b <= 96)
            self.assertEqual(b-a, 8)
        with self.assertRaises(ValueError):
            peak_trial.candidates({}, END, timezone.utc, [0] * 96)
        with self.assertRaises(ValueError):
            peak_trial.candidates({}, END, timezone.utc, [0] * 95)

    def test_saved_trial_has_paired_later_dates(self):
        path = Path(__file__).resolve().parents[1] / "docs/evaluation/phase3/peak_trial.json"
        result = json.loads(path.read_text())
        days = result["test"]["issued"]["days"]
        self.assertEqual(days + sum(result["test_exclusions"].values()), 96)
        self.assertEqual({v["days"] for v in result["test"].values()}, {days})
        self.assertEqual(result["meets_all_targets"], all(result["checks"].values()))
        self.assertFalse(result["auto_promote"])


class DurableCopies(Base):
    def setUp(self):
        super().setUp()
        self.enterContext(patch.object(live, "now", return_value=END))
        self.owner = "LOAD@EXAMPLE.ORG"
        login = self.api.post("/api/auth/register", json=setup(2, 2)).raise_for_status().json()
        self.api.headers["X-CSRF-Token"] = login["csrf"]
        self.path = "/api/impact?format=json&end=" + END.date().isoformat()

    def fresh(self):
        return self.api.get(self.path).raise_for_status().json()

    def test_separate_process_can_read_snapshot_and_logout_removes_it(self):
        report = self.fresh()
        # A new process opens the disposable local DB and reads its stored copy.
        code = """
import time
from backend.app import storage, report_store
with storage.transaction() as db:
    row = db.execute('SELECT token,run,snapshot FROM report_copies').fetchone()
    print(report_store.fetch(db,row[0],row[1],time.time(),snapshot=row[2])['snapshot'])
"""
        run = subprocess.run([sys.executable, "-B", "-c", code], text=True, capture_output=True,
                             timeout=30, check=True, env={**os.environ, "WATTWISE_DB": self.db, "WATTWISE_HOSTED": "0"})
        self.assertEqual(run.stdout.strip(), report["snapshot"])
        self.api.post("/api/auth/logout").raise_for_status()
        with storage.transaction() as db:
            self.assertFalse(db.execute("SELECT 1 FROM report_copies").fetchone())

    def test_no_cross_report_eviction_and_no_lost_input_changes(self):
        first = self.fresh()
        for i in range(35):
            live.manual(self.owner, "R001", 0, i)
            current = self.fresh()
            self.assertNotEqual(first["snapshot"], current["snapshot"])
        link = "/api/impact?format=json&snapshot=" + first["snapshot"]
        self.assertEqual(self.api.get(link).json(), first)
        with storage.transaction(True) as db:
            db.execute("DELETE FROM campus_manual WHERE owner=?", (self.owner,))
        self.assertEqual(self.fresh()["usage"], first["usage"])

    def test_concurrent_replacements_and_reads(self):
        baseline = self.fresh()
        def operation(i):
            if i % 3:
                r = self.fresh()
                self.assertEqual(r["snapshot"], impact.identify({k:v for k,v in r.items() if k != "snapshot"})["snapshot"])
                self.assertEqual(r["coverage"], baseline["coverage"])
                return r["usage"]["inr"]
            live.manual(self.owner, "R001", 0, i)
        with ThreadPoolExecutor(6) as workers:
            results = list(workers.map(operation, range(45)))
        self.assertEqual(sum(x is not None for x in results), 30)
        live.manual(self.owner, "R001", 0, 200)
        self.assertNotEqual(self.fresh()["usage"], baseline["usage"])

    def test_wrong_revision_does_not_mutate_report_generation(self):
        self.fresh()
        with storage.transaction() as db:
            before = report_store.version(db, self.owner)
        with self.assertRaises(RuntimeError), storage.transaction(True) as db:
            db.execute("INSERT INTO campus_manual VALUES(?,?,?,?,?,?)",
                       (self.owner, "R001", END.isoformat(), 0, 1, END.isoformat()))
            raise RuntimeError("rollback")
        with storage.transaction() as db:
            self.assertEqual(before, report_store.version(db, self.owner))


class DemoHistory(Base):
    def test_virtual_history_matches_seed_and_new_day_stays_local(self):
        self.login()
        state = self.api.get("/api/overview").raise_for_status().json()
        run = state["run"]
        with storage.transaction() as db:
            source = demo_sessions.seed(db)
            count = db.execute("SELECT count(*) FROM readings WHERE run=?", (source,)).fetchone()[0]
            copied = db.execute("SELECT count(*) FROM readings WHERE run=?", (run,)).fetchone()[0]
            self.assertLess(copied, count / 50)
            def values(key):
                return db.execute("""SELECT room,time,kw,occupants,temperature,quality
                                     FROM simulation_readings WHERE run=? ORDER BY room,time""", (key,)).fetchall()
            self.assertEqual(values(source), values(run))
        self.api.post("/api/simulation/advance", json={k:state[k] for k in ("run","clock")}).raise_for_status()
        with storage.transaction() as db:
            self.assertEqual(len(values(source)), count)
            self.assertGreater(len(values(run)), count)
