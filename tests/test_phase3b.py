"""Prospective evaluation and read-only multi-campus behavior on disposable databases."""
from datetime import timedelta
import json
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.app import live, storage, prospective as trial, impact
from backend.app.main import app
from backend.app.account_model import STEP
from scripts.impact_sample import END
from scripts.benchmark_impact import setup
from tests.test_improvements import Base

URL = "/api/impact/trials"
SHARE = "/api/impact/memberships"
OWNER = "NORTH@EXAMPLE.ORG"


class Local(Base):
    def setUp(self):
        self.enterContext(patch.object(trial, "worker"))
        self.clock = self.enterContext(patch.object(live, "now", return_value=END))
        super().setUp()
        self.register(self.api, "North", 8)

    def register(self, client, campus, days=2):
        body = dict(setup(1, days), campus=campus, email=campus.lower() + "@example.org")
        reg = client.post("/api/auth/register", json=body).raise_for_status().json()
        client.headers["X-CSRF-Token"] = reg["csrf"]
        return client

    def other(self, name):
        api = TestClient(app)
        self.addCleanup(api.close)
        return self.register(api, name)


class Trials(Local):
    def enroll(self):
        return self.api.post(URL, json={"room": "R001"}).raise_for_status().json()["id"]

    def readings(self, start, end=96, receipt=None):
        with storage.transaction(True) as db:
            for i in range(1, end+1):
                when = start + i * STEP
                db.execute("INSERT INTO campus_samples VALUES (?,?,?,?,?,?,?)",
                           (OWNER, "R001", when.isoformat(), i / 10, None, (receipt or when).isoformat(), None))

    def check(self, key):
        return self.api.get(URL + "/" + key).raise_for_status().json()

    def test_real_model_and_fixed_device_outcome(self):
        key = self.enroll()
        self.assertFalse(trial.run_one())
        self.readings(END)
        issue = END + trial.DAY
        self.clock.return_value = issue
        self.assertTrue(trial.run_one())
        first = self.check(key)["days"][0]
        self.assertEqual(first["state"], "issued")
        self.assertEqual(len(first["predictions"]["weekly"]), 96)
        self.assertIsNone(first["predictions"]["weather"])
        self.assertEqual(len(first["predictions"]["issued"]), 96)
        self.assertFalse(trial.run_one())
        self.readings(issue)
        self.clock.return_value = issue + trial.DAY + trial.GRACE
        while trial.run_one():
            pass
        final = self.check(key)
        self.assertEqual(final["days"][0]["actual"], [i/10 for i in range(1, 97)])
        self.assertEqual(final["days"][0]["predictions"], first["predictions"])
        self.assertEqual(final["days"][1]["reason"], "missed_issue")
        self.assertEqual(final["results"]["peak_days"], 1)
        self.assertEqual(final["results"]["weather_days"], 0)
        with storage.transaction(True) as db:
            db.execute("UPDATE campus_samples SET kw=500")
        self.assertEqual(final, self.check(key))

    def test_late_receipts_and_manual_inputs_cannot_fill_gaps(self):
        key = self.enroll()
        self.readings(END)
        issue = END + trial.DAY
        self.clock.return_value = issue
        trial.run_one()
        self.readings(issue, receipt=issue + trial.DAY + trial.GRACE + STEP)
        self.clock.return_value = issue + trial.DAY
        live.manual(OWNER, "R001", 0, 15)
        self.clock.return_value += trial.GRACE
        while trial.run_one():
            pass
        result = self.check(key)
        self.assertEqual(result["days"][0]["reason"], "incomplete_device_outcome")
        self.assertEqual(result["results"]["peak_days"], 0)

    def test_scope_duplicate_and_removal(self):
        key = self.enroll()
        self.assertEqual(self.api.get(URL).json()[0]["id"], key)
        self.assertEqual(len(self.check(key)["days"]), 28)
        self.assertEqual(self.api.post(URL, json={"room": "R001"}).status_code, 409)
        self.assertEqual(self.api.post(URL, json={"room": "R2"}).status_code, 404)
        other = self.other("West")
        self.assertEqual(other.get(URL + "/" + key).status_code, 404)
        self.assertEqual(other.get(URL).json(), [])
        with storage.transaction(True) as db:
            db.execute("DELETE FROM analyst_accounts WHERE campus_id=?", (OWNER,))
            for table in ("room_trials", "trial_days"):
                self.assertFalse(db.execute(f"SELECT 1 FROM {table}").fetchone())

    def test_missed_or_changed_setup_never_backfilled(self):
        key = self.enroll()
        self.clock.return_value = END + trial.DAY
        self.assertTrue(trial.run_one())
        self.assertEqual(self.check(key)["days"][0]["state"], "pending")
        self.clock.return_value += STEP
        trial.run_one()
        self.assertEqual(self.check(key)["days"][0]["state"], "excluded")
        with storage.transaction(True) as db:
            db.execute("UPDATE analyst_accounts SET revision=revision+1")
        self.clock.return_value = END + 2 * trial.DAY
        trial.run_one()
        self.assertEqual(self.check(key)["days"][1]["reason"], "setup_changed")

    def test_stopping_preserves_history_and_frees_the_room(self):
        key = self.enroll()
        self.assertEqual(self.api.delete(URL + "/" + key).json()["stopped"], 28)
        self.assertEqual(self.api.delete(URL + "/" + key).status_code, 404)
        self.assertNotEqual(self.enroll(), key)
        self.assertEqual({d["reason"] for d in self.check(key)["days"]}, {"stopped"})

    def test_training_finishing_too_late_cannot_publish(self):
        key = self.enroll()
        self.clock.return_value = END + trial.DAY
        def slow(*args):
            self.clock.return_value += STEP
            return {"late": True}, None
        with patch.object(trial, "_predict", side_effect=slow):
            trial.run_one()
        day = self.check(key)["days"][0]
        self.assertEqual((day["state"], day["reason"], day["predictions"]), ("excluded", "missed_issue", None))


class Thresholds(unittest.TestCase):
    def test_paired_eligibility_requires_every_day_and_never_activates(self):
        actual = [1] * 95 + [4]
        forecast = dict(issued=[7] + [2] * 95, weekly=[8] + [0] * 95, median=[95, 4], weather=actual)
        pairs = [(forecast, actual)] * 28
        result = trial.scores(pairs, trial.RULES)
        self.assertTrue(result["peak_eligible"] and result["weather_eligible"])
        self.assertFalse(result["auto_promote"])
        incomplete = trial.scores(pairs[:-1], trial.RULES)
        self.assertFalse(incomplete["peak_eligible"] or incomplete["weather_eligible"])
        forecast["issued"] = actual
        tied = trial.scores(pairs, trial.RULES)
        self.assertFalse(tied["peak_eligible"] or tied["weather_eligible"])


class Memberships(Local):
    def setUp(self):
        super().setUp()
        self.viewer = self.other("Viewer")
        self.recipient = self.viewer.post(SHARE + "/identity").raise_for_status().json()

    def give(self, role, api=None):
        grant = (api or self.api).post(SHARE, json=dict(self.recipient, role=role)).raise_for_status().json()
        return SHARE + "/" + grant["id"]

    def test_switching_roles_and_removal(self):
        other = self.other("West")
        first = self.give("summary")
        second = self.give("report", other)
        self.assertEqual(len(self.viewer.get(SHARE).json()["shared"]), 2)
        summary = self.viewer.get(first + "/report").raise_for_status().json()
        self.assertEqual(summary["campus"], "North")
        self.assertNotIn("R001", json.dumps(summary))
        report = self.viewer.get(second + "/report").raise_for_status().json()
        self.assertEqual(report["campus"], "West")
        self.assertEqual(report["rooms"][0]["room"], "R001")
        self.assertEqual(self.viewer.get("/api/impact?format=json").json()["campus"], "Viewer")
        self.assertEqual(other.get(first + "/report").status_code, 404)
        self.assertEqual(self.viewer.delete(first).status_code, 404)
        self.api.delete(first).raise_for_status()
        self.assertEqual(self.viewer.get(first + "/report").status_code, 404)
        self.assertEqual(len(self.viewer.get(SHARE).json()["shared"]), 1)

    def test_revocation_during_calculation(self):
        path = self.give("summary")
        original = impact.analyst_snapshot
        def revoke(*args):
            r = original(*args)
            self.api.delete(path).raise_for_status()
            return r
        with patch.object(impact, "analyst_snapshot", side_effect=revoke):
            self.assertEqual(self.viewer.get(path + "/report").status_code, 404)

    def test_explicit_roles_and_account_removal(self):
        self.assertEqual(self.recipient, self.viewer.post(SHARE + "/identity").json())
        self.assertEqual(self.api.post(SHARE, json=dict(self.recipient, role="admin")).status_code, 422)
        body = dict(self.recipient, role="summary")
        self.assertEqual(self.viewer.post(SHARE, json=body).status_code, 422)
        self.assertEqual(self.api.post(SHARE, json=body, headers={"X-CSRF-Token": ""}).status_code, 403)
        self.give("summary")
        self.assertEqual(self.api.post(SHARE, json=body).status_code, 409)
        with storage.transaction(True) as db:
            db.execute("DELETE FROM analyst_accounts WHERE campus_id='VIEWER@EXAMPLE.ORG'")
        self.assertEqual(self.api.get(SHARE).json()["granted"], [])
        self.assertEqual(self.api.post(SHARE, json=body).status_code, 422)
