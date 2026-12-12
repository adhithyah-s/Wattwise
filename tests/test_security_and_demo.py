import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.app import auth
from backend.app.main import app
from backend.app.storage import transaction

ADMIN = {"campus_id": "BMSIT-DEMO-ADMIN-01", "password": "WattWise-Demo-2026"}
GETS = ["/api/overview", "/api/rooms/lab-a", "/api/forecasting", "/api/forecasting?room=lab-a", "/api/optimization",
        "/api/actions", "/api/recommendations/x", "/api/college/timetable", "/api/college/calendar?year=2026&month=12",
        "/api/college/sources", "/api/auth/session"]
POSTS = ["/api/simulation/advance", "/api/simulation/reset", "/api/simulation/occupancy", "/api/recommendations/x/decision"]


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.enterContext(patch.dict(os.environ, WATTWISE_DB=str(Path(tmp.name) / "demo.db")))
        self.api = self.enterContext(TestClient(app))

    def login(self, client=None):
        client = client or self.api
        response = client.post("/api/auth/login", json=ADMIN)
        self.assertEqual(response.status_code, 200, response.text)
        client.headers["X-CSRF-Token"] = response.json()["csrf"]
        return response.json()


class Unauthenticated(Base):
    def test_no_campus_data_without_session(self):
        for path in GETS:
            response = self.api.get(path)
            self.assertEqual(response.status_code, 401, path)
            self.assertEqual(set(response.json()), {"detail"}, path)

    def test_no_actions_without_session(self):
        self.login(TestClient(app))  # a session elsewhere must not help this client
        with transaction() as db:
            before = db.execute("SELECT id, clock FROM runs ORDER BY rowid DESC LIMIT 1").fetchone()
        for path in POSTS:
            response = self.api.post(path, json={"run": before["id"], "clock": before["clock"], "room": "lab-a",
                                                 "occupants": 1, "decision": "approve"})
            self.assertEqual(response.status_code, 401, path)
        with transaction() as db:
            after = db.execute("SELECT id, clock FROM runs ORDER BY rowid DESC LIMIT 1").fetchone()
            self.assertEqual(tuple(before), tuple(after))
            self.assertEqual(db.execute("SELECT COUNT(*) FROM overrides").fetchone()[0], 0)

    def test_forged_cookie_rejected(self):
        self.api.cookies.set(auth.COOKIE, "forged-token")
        self.assertEqual(self.api.get("/api/overview").status_code, 401)

    def test_docs_and_schema_hidden(self):
        for path in ("/docs", "/openapi.json", "/redoc"):
            response = self.api.get(path)
            self.assertNotIn("recommendations", response.text)


class Login(Base):
    def test_student_unknown_and_id_only_logins_fail(self):
        attempts = [
            {"campus_id": "BMSIT-STUDENT-01", "password": "WattWise-Demo-2026"},
            {"campus_id": "1BY23CS001", "password": "anything"},
            {"campus_id": "UNKNOWN", "password": ""},
            {"campus_id": "BMSIT-DEMO-ADMIN-01", "password": ""},
            {"campus_id": "BMSIT-DEMO-ADMIN-01", "password": "wrong-password"},
        ]
        for body in attempts:
            response = self.api.post("/api/auth/login", json=body)
            self.assertEqual(response.status_code, 401, body)
            self.assertNotIn(auth.COOKIE, response.cookies)
        self.assertEqual(self.api.get("/api/overview").status_code, 401)

    def test_admin_login_session_and_logout(self):
        data = self.login()
        self.assertEqual((data["name"], data["role"]), ("Ananya Rao", "Campus Facilities Administrator"))
        self.assertTrue(data["prototype"])
        self.assertEqual(self.api.get("/api/overview").status_code, 200)
        self.api.post("/api/auth/logout")
        self.assertEqual(self.api.get("/api/overview").status_code, 401)

    def test_controls_require_csrf_token(self):
        self.login()
        overview = self.api.get("/api/overview").json()
        del self.api.headers["X-CSRF-Token"]
        response = self.api.post("/api/simulation/advance", json={"run": overview["run"], "clock": overview["clock"]})
        self.assertEqual(response.status_code, 403)

    def test_session_expires(self):
        self.login()
        old = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()
        with transaction(True) as db:
            db.execute("UPDATE sessions SET last_seen=?", (old,))
        response = self.api.get("/api/overview")
        self.assertEqual(response.status_code, 401)
        self.assertIn("expired", response.json()["detail"])

    def test_repeated_failures_are_throttled(self):
        for _ in range(5):
            self.api.post("/api/auth/login", json={"campus_id": "BMSIT-DEMO-ADMIN-01", "password": "nope"})
        self.assertEqual(self.api.post("/api/auth/login", json=ADMIN).status_code, 429)


class Demonstrations(Base):
    def setUp(self):
        super().setUp()
        self.login()
        overview = self.api.get("/api/overview").json()
        self.clock = {"run": overview["run"], "clock": overview["clock"]}

    def advance(self, n=1):
        for _ in range(n):
            response = self.api.post("/api/simulation/advance", json=self.clock)
            self.assertEqual(response.status_code, 200, response.text)
            self.clock = response.json()

    def test_forecasting_demo(self):
        data = self.api.get("/api/forecasting?room=lab-a").json()
        self.assertEqual(data["horizon"]["intervals"], 96)
        self.assertEqual(len(data["per_room"]["lab-a"]), 96)
        self.assertEqual(len(data["series"]), 192)
        self.assertLess(data["evaluation"]["train_through"], data["evaluation"]["test_from"])
        self.assertLessEqual(data["evaluation"]["test_through"], data["issued"])
        groups = {g["group"] for g in data["contributions"]["groups"]}
        self.assertTrue({"Timetable", "Academic calendar", "Weather forecast", "Past load (same time last week)"} <= groups)
        self.assertGreater(next(r for r in data["rooms"] if r["id"] == "lab-a")["waste"]["kwh"], 0)
        self.assertGreater(data["per_room"]["lab-a"][0]["time"], data["issued"])

    def test_savings_demo(self):
        self.advance(18)
        opt = self.api.get("/api/optimization").json()
        rec = opt["pending"][0]
        self.assertEqual({p["action"]: p["kwh"] for p in rec["plans"]},
                         {"Keep running": 4.8, "Defer 15 min": 1.3, "Shut down now": 0.8})
        self.assertEqual(rec["estimated_kwh"], 4.0)
        self.assertTrue(all(c["passed"] for c in rec["revalidation_preview"]))
        protected = {c["room"]: c for c in opt["cases"]}
        self.assertFalse(any(p["feasible"] for p in protected["server-c"]["plans"][1:]))
        event = self.api.post(f"/api/recommendations/{rec['id']}/decision", json={"decision": "approve"}).json()
        self.assertEqual((event["outcome"], event["actor"]), ("executed", "BMSIT-DEMO-ADMIN-01"))
        overview = self.api.get("/api/overview").json()
        self.assertEqual((overview["estimated_kwh"], overview["saved_kwh"]), (4.0, 0))
        self.advance()
        self.assertEqual(self.api.get("/api/overview").json()["saved_kwh"], 0.5)
        self.advance(7)
        history = self.api.get("/api/actions").json()[0]
        self.assertEqual((len(history["intervals"]), history["saved_kwh"]), (8, 4.0))
        self.assertTrue(all(i["recommendation"] == rec["id"] for i in history["intervals"]))

    def test_returning_occupant_blocks(self):
        self.api.post("/api/simulation/reset", json=self.clock).raise_for_status()
        self.clock = {k: self.api.get("/api/overview").json()[k] for k in ("run", "clock")}
        self.advance(18)
        rec = self.api.get("/api/optimization").json()["pending"][0]
        self.api.post("/api/simulation/occupancy", json={**self.clock, "room": "lab-a", "occupants": 1}).raise_for_status()
        event = self.api.post(f"/api/recommendations/{rec['id']}/decision", json={"decision": "approve"}).json()
        self.assertEqual(event["outcome"], "blocked")
        self.assertIn("occupant returned", event["reason"])

    def test_college_records_are_sourced(self):
        data = self.api.get("/api/college/timetable?department=CSE&section=A&weekday=3").json()
        self.assertTrue(data["rows"])
        for row in data["rows"]:
            self.assertTrue(row["source"].startswith("https://bmsit.ac.in/"))
            self.assertEqual(row["status"], "verified")
            self.assertTrue(row["academic_year"] and row["effective_from"])
        holiday = self.api.get("/api/college/timetable?on=2026-11-27").json()
        self.assertIn("Kanakadasa Jayanti", holiday["message"])
        empty = self.api.get("/api/college/calendar?year=2027&month=3").json()
        self.assertFalse(empty["verified"])
        self.assertIn("No verified", empty["message"])
        dec = self.api.get("/api/college/calendar?year=2026&month=12").json()
        self.assertTrue(any("Internal Assessment 2" in e for d in dec["days"] for e in d["events"]))

    def test_timetable_drives_occupancy(self):
        room = self.api.get("/api/rooms/cvr-411c").json()
        # Thursday 10 Dec 2026: sections E and F have verified lab periods in CVR 411C.
        self.assertTrue(room["classes"])
        self.assertTrue(all("CVR 411C" in c["rooms"] for c in room["classes"]))
        self.assertTrue(room["sessions"])


if __name__ == "__main__":
    unittest.main()
