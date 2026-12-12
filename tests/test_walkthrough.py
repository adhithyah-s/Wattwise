import os
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.app.main import app
from backend.app.storage import transaction


class Walkthrough(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.enterContext(patch.dict(os.environ, WATTWISE_DB=str(Path(tmp.name)/"demo.db")))
        self.api = self.enterContext(TestClient(app))
        login = self.api.post("/api/auth/login",json={"campus_id":"BMSIT-DEMO-ADMIN-01","password":"WattWise-Demo-2026"})
        self.assertEqual(login.status_code,200,login.text)
        self.api.headers["X-CSRF-Token"] = login.json()["csrf"]
        self.overview = self.api.get("/api/overview").json()
        self.clock = {key:self.overview[key] for key in ("run","clock")}

    def advance(self):
        response = self.api.post("/api/simulation/advance",json=self.clock)
        self.assertEqual(response.status_code,200,response.text)
        self.clock = response.json()

    def pending(self):
        self.assertEqual(self.clock["clock"], "2026-12-10T12:00:00+05:30")
        for _ in range(16):
            self.advance()
        self.advance()
        self.assertIsNone(self.api.get("/api/rooms/lab-a").json()["recommendation"])
        self.advance()
        return self.api.get("/api/rooms/lab-a").json()["recommendation"]

    def decide(self,rec,decision="approve"):
        return self.api.post("/api/recommendations/"+rec["id"]+"/decision",json={"decision":decision}).json()

    def test_replay_and_persistence(self):
        rec = self.pending()
        self.assertEqual([p["kwh"] for p in rec["plans"]],[0.8,1.3,4.8])
        self.assertEqual(rec["estimated_kwh"],4)
        with ThreadPoolExecutor(2) as pool:
            outcomes = list(pool.map(lambda _:self.decide(rec),range(2)))
        self.assertEqual(outcomes[0],outcomes[1])
        self.assertEqual(outcomes[0]["outcome"],"executed")
        self.assertEqual(self.api.get("/api/overview").json()["saved_kwh"],0)
        devices = self.api.get("/api/rooms/lab-a").json()["equipment"]
        self.assertEqual([d["state"] for d in devices],["off","on"])
        old = dict(self.clock)
        self.advance()
        self.assertEqual(self.api.post("/api/simulation/advance",json=old).status_code,409)
        self.assertEqual(self.api.get("/api/overview").json()["saved_kwh"],0.5)
        for _ in range(8):
            self.advance()
        with TestClient(app, cookies=self.api.cookies) as reopened:
            events = reopened.get("/api/actions").json()
        # Timetable rooms now produce their own recommendations (which expire unanswered); check Lab A's decision.
        events = [e for e in events if e.get("room") == "lab-a"]
        self.assertEqual(len(events),1)
        self.assertEqual(len(events[0]["intervals"]),8)
        self.assertEqual(events[0]["saved_kwh"],4)

    def test_occupancy_and_reset(self):
        rec = self.pending()
        response = self.api.post("/api/simulation/occupancy",json={**self.clock,"room":"lab-a","occupants":1})
        self.assertEqual(response.status_code,200)
        self.assertEqual(self.decide(rec)["outcome"],"blocked")
        self.advance()
        self.assertEqual(self.api.get("/api/overview").json()["saved_kwh"],0)
        self.api.post("/api/simulation/reset",json=self.clock).raise_for_status()
        fresh = self.api.get("/api/overview").json()
        self.assertNotEqual(fresh["run"],self.clock["run"])
        self.assertEqual(fresh["forecast"],self.overview["forecast"])
        self.assertEqual(fresh["demand_kw"],self.overview["demand_kw"])
        self.assertEqual(self.api.get("/api/actions").json(),[])
        self.assertEqual(self.api.get("/api/recommendations/"+rec["id"]).status_code,404)

    def test_rejection_and_protected_rooms(self):
        rec = self.pending()
        self.assertEqual(self.decide(rec,"reject")["outcome"],"rejected")
        self.advance()
        for key in ("lab-a","class-b","server-c"):
            room=self.api.get("/api/rooms/"+key).json()
            self.assertIsNone(room["recommendation"])
            self.assertTrue(all(d["state"] == "on" for d in room["equipment"]))
        self.assertEqual(self.api.get("/api/rooms/class-b").json()["status"],"After-hours occupancy")
        self.assertEqual(self.api.get("/api/rooms/server-c").json()["status"],"Protected")

    def test_expiry_and_missing_evidence(self):
        old = self.pending()
        self.advance()
        self.assertEqual(self.decide(old)["outcome"],"expired")
        rec = self.api.get("/api/rooms/lab-a").json()["recommendation"]
        with transaction(True) as db:
            db.execute("UPDATE readings SET kw=NULL, quality='missing' WHERE run=? AND room='lab-a' AND time=?",
                       (self.clock["run"],self.clock["clock"]))
        self.assertIsNone(self.api.get("/api/overview").json()["demand_kw"])
        self.assertEqual(self.decide(rec)["outcome"],"blocked")
        self.advance()
        self.assertIsNone(self.api.get("/api/rooms/lab-a").json()["recommendation"])

    def test_forecast(self):
        data = self.overview
        self.assertEqual(len(data["forecast"]),7)
        self.assertLess(data["evaluation"]["train_through"],data["evaluation"]["test_from"])
        for key, series in data["forecast"].items():
            self.assertEqual(len(series),96)
            self.assertEqual(len({p["time"] for p in series}),96)
            self.assertGreater(series[0]["time"],data["clock"])
            self.assertIn("baseline_mae_kw",data["evaluation"]["rooms"][key])


