"""Paired-room evidence and scenario boundaries, always using disposable data."""
from datetime import timedelta
import json
import shutil
import subprocess
from unittest.mock import patch

from backend.app import live, storage
from scripts.score_pilot import review
from tests.test_guided_setup import at, wizard_body
from tests.test_improvements import Base


class PilotWorkflow(Base):
    def setUp(self):
        super().setUp()
        self.clock = self.enterContext(patch.object(live, "now", return_value=at(17)))
        session = self.api.post("/api/auth/register", json=wizard_body(mode="sensor")).raise_for_status().json()
        self.api.headers["X-CSRF-Token"] = session["csrf"]
        self.keys = {r:self.api.post("/api/account/devices/key", params={"room":r}).raise_for_status().json()["key"]
                     for r in ("lab-1", "room-2")}
        self.rows = []

    def sample(self, step, room, power, count=0):
        instant = at(17) + timedelta(minutes=15 * step)
        self.clock.return_value = instant
        data = dict(interval_end=instant.isoformat(), kw=power, occupants=count)
        self.api.post("/api/campus/readings", headers={"X-Device-Key":self.keys[room]}, json=data).raise_for_status()
        self.rows.append(dict(room=room, interval_end=instant.isoformat(), kw=str(power), scheduled="0",
                              occupants=str(count), intervention=str(int(room=="lab-1" and step>0))))

    def switch(self):
        self.sample(0,"lab-1",2.2)
        self.sample(0,"room-2",2.0)
        data = self.api.get("/api/account/workspace").raise_for_status().json()
        flag = next(f for f in data["flags"] if f["room"] == "lab-1")
        self.api.post("/api/account/actions", json=dict(room="lab-1", decision="switched_off",
                      equipment=[i["equipment"] for i in flag["switch_off"]],
                      interval_end=flag["interval_end_utc"], reading_revision=flag["reading_revision"])).raise_for_status()

    def report(self):
        return self.api.get("/api/account/pilot", params=dict(room="lab-1",control="room-2")).raise_for_status().json()

    def test_full_device_window_and_independent_reconciliation(self):
        self.switch()
        self.assertEqual(self.report()["pilot"]["status"], "incomplete")
        for step in range(1,17):
            self.sample(step,"lab-1",.2)
            self.sample(step,"room-2",1.5)
        report = self.report()
        evidence = report["pilot"]
        self.assertEqual(evidence["status"], "review_required")
        self.assertFalse(evidence["verified"])
        self.assertEqual(evidence["adjusted"], dict(kwh=6, inr=48, kg=4.26))
        self.assertEqual(report["follow_up"]["net"]["kwh"], 8)
        pairs = [dict(room="lab-1", control="room-2", decision_time=at(17).isoformat())]
        self.assertEqual(review(report,self.rows,pairs)["adjusted_kwh"], 6)
        self.assertNotIn("guided@example.org", str(report).lower())
        if shutil.which("node"):
            # Exercise the browser client's actual text path, including the Blob conversion.
            data = self.api.get("/api/account/pilot?room=lab-1&control=room-2").raise_for_status().content
            script = """
import {requestSnapshot} from './frontend/src/api/client.js';
import {readFileSync} from 'node:fs';
const raw = readFileSync(0);
globalThis.fetch = async () => new Response(raw);
const result = await requestSnapshot('/account/pilot');
process.stdout.write(await new Blob([result.text]).text());
"""
            saved = subprocess.run(["node", "--input-type=module", "-e", script], input=data,
                                   cwd=storage.ROOT, capture_output=True, timeout=15, check=True).stdout
            self.assertEqual(saved, data)
            self.assertEqual(review(json.loads(saved), self.rows, pairs)["adjusted_kwh"], 6)
        with patch.dict(self.rows[-1], kw="1.8"), patch.dict(self.rows[-3], kw="1.2"):
            self.assertEqual(review(report,self.rows,pairs)["status"], "mismatch")
        with patch.dict(pairs[0], control="other"), self.assertRaises(ValueError):
            review(report,self.rows,pairs)

    def test_no_data_unknown_room_and_same_room(self):
        self.assertEqual(self.report()["pilot"]["status"], "no_actions")
        for other in ("lab-1","unknown"):
            r = self.api.get("/api/account/pilot", params=dict(room="lab-1",control=other))
            self.assertEqual(r.status_code, 422)

    def test_missing_control_power_or_occupied_does_not_qualify(self):
        self.switch()
        for step in range(1,17):
            self.sample(step,"lab-1",.2)
            if step > 1:
                self.sample(step,"room-2",1.5, int(step==2))
        self.assertIsNone(self.report()["pilot"]["adjusted"])
        self.sample(1,"room-2",1.5)
        self.clock.return_value = at(21)
        result = self.report()["pilot"]
        self.assertIsNone(result["adjusted"])
        self.assertIn("occupied", result["events"][0]["excluded"])

    def test_manual_override_cannot_stand_in_for_device_power(self):
        self.switch()
        for step in range(1,17):
            self.sample(step,"lab-1",.2)
            self.sample(step,"room-2",1.5)
        with storage.transaction(True) as db:
            db.execute("INSERT INTO campus_manual VALUES (?,?,?,?,?,?)",
                       ("GUIDED@EXAMPLE.ORG", "room-2", at(18).isoformat(), 1.5, None, at(18).isoformat()))
        pilot = self.report()["pilot"]
        self.assertIsNone(pilot["adjusted"])
        self.assertIn("room-2 needs device", pilot["events"][0]["excluded"])

    def test_relative_increase_is_preserved(self):
        self.switch()
        for step in range(1,17):
            self.sample(step,"lab-1",2.5)
            self.sample(step,"room-2",2)
        self.assertEqual(self.report()["pilot"]["adjusted"]["kwh"], -1.2)


class Scenarios(Base):
    def test_defaults_agree_and_recovery_changes_payback(self):
        self.login()
        self.assertEqual(self.api.get("/api/account/pilot?room=a&control=b").status_code,403)
        total = self.api.get("/api/overview").json()["extrapolation"]["total"]
        def scenario(fraction):
            return self.api.get("/api/what-if",params={"recovery":fraction}).raise_for_status().json()["campus"]
        full = scenario(1)
        self.assertFalse(full["verified"])
        self.assertEqual(full["annual_inr"],round(total["inr"]))
        self.assertAlmostEqual(scenario(.5)["annual_kwh"],full["annual_kwh"]/2,delta=.1)
        self.assertIsNone(scenario(0)["payback_months"])
        self.assertEqual(self.api.get("/api/what-if?recovery=1.1").status_code,422)
