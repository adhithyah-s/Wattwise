"""Changing or deleting campus data needs the account password, confirmed on the server in the last 10 minutes."""
import os
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.app import auth
from backend.app.main import app
from tests.test_guided_setup import wizard_body

PASSWORD = "guided-setup-password"


class ConfirmPassword(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.enterContext(patch.dict(os.environ, WATTWISE_DB=str(Path(tmp.name) / "confirm.db")))
        self.api = self.enterContext(TestClient(app))
        body = wizard_body()
        self.assertEqual(self.api.post("/api/auth/register", json=body).status_code, 200)
        # Sign in again so the fresh-signup window does not apply.
        self.api.cookies.clear()
        login = self.api.post("/api/auth/login", json={"campus_id": body["email"], "password": PASSWORD})
        self.assertEqual(login.status_code, 200, login.text)
        self.api.headers["X-CSRF-Token"] = login.json()["csrf"]

    def setup_body(self):
        data = self.api.get("/api/account/workspace").json()
        return data, {k: v for k, v in data["setup"].items()}

    def test_changes_are_refused_until_the_password_is_confirmed(self):
        data, setup = self.setup_body()
        save = lambda: self.api.post(f"/api/account/workspace?revision={data['revision']}", json=setup)
        self.assertEqual(save().status_code, 428)
        self.assertEqual(self.api.post("/api/account/devices/key?room=lab-1").status_code, 428)
        # A live count is allowed without the password; changing saved data is not.
        self.assertEqual(self.api.post("/api/account/rooms/count", json={"room": "lab-1", "occupants": 1}).status_code, 200)
        self.assertEqual(self.api.post("/api/account/confirm", json={"password": "wrong-password"}).status_code, 403)
        self.assertFalse(self.api.get("/api/account/confirm").json()["confirmed"])
        self.assertEqual(self.api.post("/api/account/confirm", json={"password": PASSWORD}).status_code, 200)
        self.assertTrue(self.api.get("/api/account/confirm").json()["confirmed"])
        self.assertEqual(save().status_code, 200)

    def test_confirmation_expires_after_ten_minutes(self):
        self.api.post("/api/account/confirm", json={"password": PASSWORD})
        later = auth.now() + timedelta(minutes=11)
        with patch.object(auth, "now", return_value=later):
            self.assertEqual(self.api.post("/api/account/devices/key?room=lab-1").status_code, 428)

    def test_wrong_passwords_are_throttled(self):
        for _ in range(5):
            self.api.post("/api/account/confirm", json={"password": "wrong-password"})
        self.assertEqual(self.api.post("/api/account/confirm", json={"password": PASSWORD}).status_code, 429)

    def test_revoke_key_delete_readings_and_delete_account(self):
        self.api.post("/api/account/confirm", json={"password": PASSWORD})
        key = self.api.post("/api/account/devices/key?room=lab-1").json()["key"]
        self.api.post("/api/account/rooms/count", json={"room": "lab-1", "occupants": 0, "kw": 1.0})
        self.assertEqual(self.api.post("/api/account/devices/revoke?room=lab-1").json(), {"revoked": True, "room": "lab-1"})
        sent = self.api.post("/api/campus/readings", headers={"X-Device-Key": key},
                             json={"interval_end": "2026-12-14T10:00:00+05:30", "occupants": 1})
        self.assertEqual(sent.status_code, 401)
        self.assertEqual(self.api.post("/api/account/readings/delete", json={"source": "manual"}).json(), {"deleted": 1})
        self.assertEqual(self.api.post("/api/account/delete", json={"email": "someone@else.org"}).status_code, 422)
        self.assertEqual(self.api.post("/api/account/delete", json={"email": "guided@example.org"}).json(), {"deleted": True})
        self.assertEqual(self.api.post("/api/auth/login", json={"campus_id": "guided@example.org", "password": PASSWORD}).status_code, 401)


class RecoveryCode(unittest.TestCase):
    """No mail server: a recovery code shown at signup resets a forgotten password."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.enterContext(patch.dict(os.environ, WATTWISE_DB=str(Path(tmp.name) / "recovery.db")))
        self.api = self.enterContext(TestClient(app))
        signup = self.api.post("/api/auth/register", json=wizard_body())
        self.code = signup.json()["recovery_code"]
        self.api.cookies.clear()

    def reset(self, code, password="a-brand-new-password"):
        return self.api.post("/api/auth/reset", json={"email": "guided@example.org", "recovery_code": code, "password": password})

    def test_code_resets_password_once(self):
        self.assertRegex(self.code, r"^[A-Z0-9]{4}(-[A-Z0-9]{4}){3}$")
        self.assertEqual(self.reset("WRONG-CODE-0000").status_code, 403)
        done = self.reset(self.code.lower().replace("-", " "))
        self.assertEqual(done.status_code, 200, done.text)
        self.assertNotEqual(done.json()["recovery_code"], self.code)
        login = lambda p: self.api.post("/api/auth/login", json={"campus_id": "guided@example.org", "password": p}).status_code
        self.assertEqual(login(PASSWORD), 401)
        self.assertEqual(login("a-brand-new-password"), 200)
        self.assertEqual(self.reset(self.code).status_code, 403)  # used up

    def test_unknown_email_gets_the_same_answer(self):
        other = self.api.post("/api/auth/reset", json={"email": "nobody@example.org", "recovery_code": self.code, "password": "a-brand-new-password"})
        self.assertEqual((other.status_code, other.json()["detail"]), (403, "That email and recovery code do not match."))
