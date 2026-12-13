"""Local background peak jobs and snapshot pagination."""
from concurrent.futures import ThreadPoolExecutor
import time
from unittest.mock import patch

from backend.app import accounts, forecast_jobs as jobs, live, storage
from scripts.benchmark_impact import setup
from scripts.impact_sample import END
from tests.test_improvements import Base

URL = "/api/impact/forecast-jobs"
OWNER = "LOAD@EXAMPLE.ORG"


class Queue(Base):
    def setUp(self):
        # Drive the worker ourselves so races and lease expiry are reproducible.
        self.enterContext(patch.object(jobs, "worker"))
        super().setUp()
        self.enterContext(patch.object(live, "now", return_value=END))
        reg = self.api.post("/api/auth/register", json=setup(3, 2)).raise_for_status().json()
        self.api.headers["X-CSRF-Token"] = reg["csrf"]

    def submit(self):
        return self.api.post(URL).raise_for_status().json()["id"]

    def test_submit_once_ready_and_no_retraining(self):
        with ThreadPoolExecutor(max_workers=6) as pool:
            ids = list(pool.map(lambda _: jobs.submit(OWNER)["id"], range(12)))
            self.assertEqual(len(set(ids)), 1)
            self.assertEqual(sum(pool.map(lambda _: jobs.run_one(), range(4))), 1)
        self.assertEqual(ids[0], self.submit())
        result = self.api.get(URL + "/" + ids[0]).raise_for_status().json()
        self.assertEqual(result["status"], "ready")
        self.assertEqual(result["forecast"]["peak"]["covered_rooms"], 2)
        with patch.object(jobs, "calculate", side_effect=AssertionError("retrained")):
            report = self.api.get("/api/impact?format=json&forecast=true").raise_for_status().json()
        self.assertEqual(report["forecast"], result["forecast"])
        live.manual(OWNER, "R001", 0, 100)
        old = jobs.lookup(OWNER, ids[0])
        self.assertEqual((old["status"], old["forecast"]), ("stale", None))
        self.assertNotEqual(self.submit(), ids[0])

    def test_changed_during_work_cannot_publish(self):
        key = self.submit()
        def replace(*args):
            live.manual(OWNER, "R001", 0, 100)
            return {"issued": "old"}
        with patch.object(jobs, "calculate", side_effect=replace):
            self.assertTrue(jobs.run_one())
        result = jobs.lookup(OWNER, key)
        self.assertEqual(result["status"], "stale")
        self.assertIsNone(result["forecast"])

    def test_requeue_replaces_old_worker(self):
        key = self.submit()
        def replace(*args):
            live.manual(OWNER, "R001", 0, 100)
            jobs.submit(OWNER)
            return {"issued": "old"}
        with patch.object(jobs, "calculate", side_effect=replace):
            jobs.run_one()
        self.assertEqual(self.api.get(URL + "/" + key).status_code, 404)
        self.assertEqual(jobs.submit(OWNER)["status"], "queued")

    def test_recover_lease_and_fence_late_completion(self):
        key = self.submit()
        def slow(*args):
            self.assertFalse(jobs.run_one())
            with storage.transaction(True) as db:
                db.execute("UPDATE forecast_jobs SET lease=0")
            with patch.object(jobs, "calculate", return_value={"issued": "second"}):
                jobs.run_one()
            return {"issued": "late"}
        with patch.object(jobs, "calculate", side_effect=slow):
            jobs.run_one()
        self.assertEqual(jobs.lookup(OWNER, key)["forecast"]["issued"], "second")

    def test_attempt_bound_and_retry_after_failure(self):
        key = self.submit()
        with storage.transaction(True) as db:
            db.execute("UPDATE forecast_jobs SET lease=0,status='running',attempts=?", (jobs.MAX_ATTEMPTS,))
        jobs.run_one()
        self.assertEqual(jobs.lookup(OWNER, key)["status"], "failed")
        self.assertNotEqual(key, self.submit())
        with patch.object(jobs, "calculate", side_effect=ValueError), self.assertLogs(jobs.log, "ERROR"):
            jobs.run_one()
        self.assertEqual(self.api.get(URL + "/" + self.submit()).json()["status"], "queued")

    def test_weekly_fallback_only_when_covered(self):
        self.submit()
        with patch.object(accounts.account_model, "forecast", side_effect=ImportError), self.assertLogs(jobs.log):
            jobs.run_one()
            self.assertEqual(jobs.submit(OWNER)["status"], "insufficient_data")
            from scripts.impact_sample import fixture
            body, revision, tables, *_ = fixture(1, 7)
            result = jobs.calculate(OWNER, body, revision, tables, END)
            self.assertEqual(result["peak"]["contributors"][0]["method"], "Weekly baseline")

    def test_account_scope_and_delete(self):
        self.assertEqual(self.api.post(URL, headers={"X-CSRF-Token": ""}).status_code, 403)
        key = self.submit()
        self.api.post("/api/auth/logout").raise_for_status()
        body = setup(1, 2)
        body["email"] = "other@example.org"
        self.api.post("/api/auth/register", json=body).raise_for_status()
        self.assertEqual(self.api.get(URL + "/" + key).status_code, 404)
        with storage.transaction(True) as db:
            db.execute("DELETE FROM analyst_accounts WHERE campus_id=?", (OWNER,))
            self.assertFalse(db.execute("SELECT * FROM forecast_jobs WHERE id=?", (key,)).fetchone())

    def test_summary_round_trip_and_frozen_page_order(self):
        short = self.api.get("/api/impact?format=summary&forecast=true").raise_for_status().json()
        link = "/api/impact?snapshot=" + short["snapshot"]
        report = self.api.get(link + "&format=json").json()
        self.assertNotIn("rooms", short)
        self.assertNotIn("contributors", short["peak"])
        self.assertNotIn("contributors", short["forecast"]["peak"])
        live.manual(OWNER, "R001", 0, 100)
        for name, expected in [("rooms", report["rooms"]), ("decisions", report["decisions"]),
                               ("contributors", report["peak"]["contributors"]),
                               ("forecast_contributors", report["forecast"]["peak"]["contributors"])]:
            items, offset = [], 0
            while offset is not None:
                page = self.api.get("/api/impact/details", params=dict(snapshot=short["snapshot"],
                                    section=name, offset=offset, limit=1)).raise_for_status().json()
                self.assertEqual(page["total"], short["counts"][name])
                items += page["items"]
                offset = page["next_offset"]
            self.assertEqual(items, expected)
        self.assertEqual(short, self.api.get(link + "&format=summary").json())
        for invalid in ["limit=101", "limit=0", "offset=-1"]:
            path = "/api/impact/details?section=rooms&snapshot=" + short["snapshot"]
            self.assertEqual(self.api.get(path + "&" + invalid).status_code, 422)


class Worker(Base):
    def test_lifespan_worker_no_data(self):
        with patch.object(live, "now", return_value=END):
            reg = self.api.post("/api/auth/register", json=setup(1, 1)).raise_for_status().json()
            result = self.api.post(URL, headers={"X-CSRF-Token": reg["csrf"]}).raise_for_status().json()
            deadline = time.monotonic() + 10
            while result["status"] in ("queued", "running") and time.monotonic() < deadline:
                time.sleep(.05)
                result = self.api.get(URL + "/" + result["id"]).raise_for_status().json()
            self.assertEqual(result["status"], "insufficient_data")
            self.assertIsNone(result["forecast"])
