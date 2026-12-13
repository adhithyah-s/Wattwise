"""New accounts get occupancy from the timetable, a sensor, a CSV or a count typed on the dashboard."""
import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.app import live
from backend.app.main import app

IST = timezone(timedelta(hours=5, minutes=30))
MONDAY = datetime(2026, 12, 14, tzinfo=IST)


def at(hour, minute=0, day=MONDAY):
    return (day + timedelta(hours=hour, minutes=minute)).astimezone(timezone.utc)


def wizard_body(email="guided@example.org", mode="timetable", calendar=""):
    # The shape the guided setup sends: idle power and class details left empty.
    return {"name": "Guided User", "email": email, "password": "guided-setup-password",
            "campus": "Guided Campus", "tariff": 8, "emissions": 0.71, "occupancy_mode": mode,
            "datasets": {
                "rooms": "room,name,type,capacity,idle_kw\nlab-1,Computer Lab,Lab,30,\nroom-2,Room 2,Classroom,60,",
                "timetable": "room,weekday,start,end,department,semester,section,subject,effective_from\n"
                             "lab-1,Monday,09:00,16:00,,,,,\nroom-2,Monday,09:00,12:00,,,,,",
                "calendar": calendar or "date,event,type",
                "equipment": "room,equipment,category,rated_kw,current_kw,state,essential,shutdown_permitted\n"
                             "lab-1,Network switch,General,0.2,0.2,on,true,false\n"
                             "lab-1,Workstations,General,2.0,2.0,on,false,true"}}


class GuidedSetup(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.enterContext(patch.dict(os.environ, WATTWISE_DB=str(Path(tmp.name) / "guided.db")))
        self.api = self.enterContext(TestClient(app))
        self.clock = self.enterContext(patch.object(live, "now"))
        self.clock.return_value = at(10)

    def register(self, **kwargs):
        response = self.api.post("/api/auth/register", json=wizard_body(**kwargs))
        self.assertEqual(response.status_code, 200, response.text)
        self.api.headers["X-CSRF-Token"] = response.json()["csrf"]

    def decision(self, choice="switched_off"):
        flag = self.occupancy()[1]["flags"][0]
        return {"room": flag["room"], "decision": choice,
                "interval_end": flag["interval_end_utc"], "reading_revision": flag["reading_revision"],
                "equipment": [d["equipment"] for d in flag["switch_off"]] if choice == "switched_off" else []}

    def occupancy(self, room="lab-1"):
        data = self.api.get("/api/account/workspace").json()
        return next(s for s in data["signals"] if s["room"] == room and s["signal"] == "Occupancy (people)"), data

    def test_timetable_estimate_fills_every_room(self):
        self.register()
        signal, data = self.occupancy()
        self.assertEqual(data["setup"]["occupancy_mode"], "timetable")
        self.assertEqual((signal["value"], signal["source"], signal["basis"]), ("30", "Timetable estimate", "Class scheduled"))
        self.clock.return_value = at(13)
        self.assertEqual(self.occupancy("room-2")[0]["value"], "0")
        self.assertEqual(self.occupancy("lab-1")[0]["value"], "30")

    def test_holiday_means_empty(self):
        self.register(calendar="date,event,type\n2026-12-14,Founders day,holiday")
        signal, _ = self.occupancy()
        self.assertEqual((signal["value"], signal["basis"]), ("0", "Closed day: Founders day"))

    def test_fresh_account_gets_waste_flag_from_meter_alone(self):
        self.register()
        key = self.api.post("/api/account/devices/key?room=lab-1").json()["key"]
        self.clock.return_value = at(18, 10)
        sent = self.api.post("/api/campus/readings", json={"interval_end": at(18).isoformat(), "kw": 2.2},
                             headers={"X-Device-Key": key})
        self.assertEqual(sent.status_code, 200, sent.text)
        flags = self.api.get("/api/account/workspace").json()["flags"]
        # Idle load comes from the essential network switch (0.2 kW), so 2.0 kW is excess.
        self.assertEqual([(f["room"], f["excess_kw"], f["occupancy_source"]) for f in flags],
                         [("lab-1", 2.0, "Timetable estimate")])

    def test_set_count_now_overrides_the_estimate(self):
        self.register()
        self.clock.return_value = at(18, 10)
        saved = self.api.post("/api/account/rooms/count", json={"room": "lab-1", "occupants": 5, "kw": 2.2})
        self.assertEqual(saved.status_code, 200, saved.text)
        signal, data = self.occupancy()
        self.assertEqual((signal["value"], signal["source"]), ("5", "Manual"))
        self.assertEqual(data["flags"], [])
        self.clock.return_value = at(18, 12)
        self.api.post("/api/account/rooms/count", json={"room": "lab-1", "occupants": 0})
        flags = self.api.get("/api/account/workspace").json()["flags"]
        self.assertEqual([(f["room"], f["occupancy_source"]) for f in flags], [("lab-1", "Manual")])
        self.assertEqual(self.api.post("/api/account/rooms/count", json={"room": "nope", "occupants": 1}).status_code, 404)
        self.assertEqual(self.api.post("/api/account/rooms/count", json={"room": "lab-1", "occupants": -1}).status_code, 422)
        del self.api.headers["X-CSRF-Token"]
        self.assertEqual(self.api.post("/api/account/rooms/count", json={"room": "lab-1", "occupants": 1}).status_code, 403)

    def test_sensor_mode_waits_for_the_device(self):
        self.register(mode="sensor")
        signal, _ = self.occupancy()
        self.assertIsNone(signal["value"])
        self.assertEqual(self.api.post("/api/auth/register", json=wizard_body("x@example.org", "guess")).status_code, 422)


if __name__ == "__main__":
    unittest.main()


class WorkspaceViews(GuidedSetup):
    """The friendly views a new account sees: room status, flag advice, a week of waste and the forecast."""

    def test_recent_people_counter_precedes_meter_and_prevents_false_waste(self):
        self.register()
        key = self.api.post("/api/account/devices/key?room=lab-1").json()["key"]
        self.clock.return_value = at(18, 15)
        for stamp, sample in [(at(18, 5), {"occupants": 4}), (at(18, 15), {"kw": 2.2})]:
            response = self.api.post("/api/campus/readings", headers={"X-Device-Key": key},
                                     json={"interval_end": stamp.isoformat(), **sample})
            self.assertEqual(response.status_code, 200)
        _, data = self.occupancy()
        self.assertEqual(data["rooms_now"][0]["status"], "In use")
        self.assertFalse(data["flags"])
        self.assertFalse(any(w["kwh"] for w in data["waste_week"]))

    def test_stale_sensor_count_is_not_current(self):
        self.register(mode="sensor")
        self.clock.return_value = at(17)
        self.api.post("/api/account/rooms/count", json={"room": "lab-1", "occupants": 3})
        self.clock.return_value = at(18)
        key = self.api.post("/api/account/devices/key?room=lab-1").json()["key"]
        self.api.post("/api/campus/readings", headers={"X-Device-Key": key},
                      json={"interval_end": at(18).isoformat(), "kw": 2.2})
        signal, data = self.occupancy()
        self.assertEqual(signal["value"], "3")  # Retain the historical signal.
        self.assertIsNone(data["rooms_now"][0]["occupants"])
        self.assertEqual(data["rooms_now"][0]["status"], "No people count")
        self.assertEqual(data["flags"], [])

    def test_no_switch_off_when_class_starts_after_last_interval(self):
        self.register()
        self.clock.return_value = at(9, 2)
        self.api.post("/api/account/rooms/count", json={"room": "lab-1", "occupants": 0, "kw": 2.2})
        _, data = self.occupancy()
        self.assertTrue(data["rooms_now"][0]["class_now"])
        self.assertEqual(data["flags"], [])

    def test_dismissal_is_for_one_interval_only(self):
        self.register()
        for minute in (0, 15):
            self.clock.return_value = at(17, minute)
            self.api.post("/api/account/rooms/count", json={"room": "lab-1", "occupants": 0, "kw": 2.2})
        self.clock.return_value = at(17, 21)
        decision = self.decision("dismissed")
        self.assertEqual(self.api.post("/api/account/actions", json=decision).status_code, 200)
        _, data = self.occupancy()
        self.assertEqual(data["waste_week"][0]["kwh"], 0.5)
        self.assertEqual(data["rooms_now"][0]["status"], "Marked not waste")
        self.assertEqual(self.api.post("/api/account/actions", json=decision).status_code, 409)
        self.clock.return_value = at(17, 30)
        self.api.post("/api/account/rooms/count", json={"room": "lab-1", "occupants": 0, "kw": 2.2})
        _, data = self.occupancy()
        self.assertIsNone(data["flags"][0]["action"])
        self.assertEqual(data["waste_week"][0]["kwh"], 1.0)

    def test_future_reading_and_zero_capacity_rejected(self):
        for dataset, csv in [("readings", f"room,interval_end,kw\nlab-1,{at(11).isoformat()},1.5"),
                             ("rooms", "room,name,type,capacity\nlab-1,Lab,Lab,0\nroom-2,Room 2,Classroom,50")]:
            with self.subTest(dataset=dataset):
                body = wizard_body()
                body["datasets"][dataset] = csv
                self.assertEqual(self.api.post("/api/auth/register", json=body).status_code, 422)

    def test_empty_account_has_a_checklist_and_no_errors(self):
        self.register()
        data = self.api.get("/api/account/workspace").json()
        self.assertEqual([r["status"] for r in data["rooms_now"]], ["No power reading", "No power reading"])
        self.assertEqual(data["forecast_series"], [])
        self.assertEqual({c["key"] for c in data["checklist"] if not c["done"]}, {"power", "history", "weather"})

    def test_flag_suggests_switch_off_and_costs_it(self):
        self.register()
        self.clock.return_value = at(17)
        self.api.post("/api/account/rooms/count", json={"room": "lab-1", "occupants": 0, "kw": 2.2})
        data = self.api.get("/api/account/workspace").json()
        flag, = data["flags"]
        self.assertEqual(flag["switch_off"], [{"equipment": "Workstations", "kw": 2.0}])
        self.assertEqual((flag["excess_kw"], flag["hourly_inr"]), (2.0, 16.0))
        self.assertEqual(data["rooms_now"][0]["status"], "Wasting power")
        self.assertEqual(data["waste_week"][0]["kwh"], 0.5)

    def test_measured_empty_room_without_schedule_is_flagged(self):
        self.register()
        self.clock.return_value = at(10)
        self.api.post("/api/account/rooms/count", json={"room": "room-2", "occupants": 0, "kw": 1.0})
        self.clock.return_value = at(13)
        self.api.post("/api/account/rooms/count", json={"room": "room-2", "occupants": 0, "kw": 1.0})
        rooms = [f["room"] for f in self.api.get("/api/account/workspace").json()["flags"]]
        self.assertEqual(rooms, ["room-2"])

    def test_week_of_readings_fills_the_forecast(self):
        self.register()
        start = at(9) - timedelta(days=7)
        rows = "\n".join(f"lab-1,{(start + timedelta(minutes=15 * i)).isoformat()},1.0,5" for i in range(4 * 24 * 7 + 1))
        body = wizard_body()
        body["datasets"]["readings"] = "room,interval_end,kw,occupants\n" + rows
        workspace = self.api.get("/api/account/workspace").json()
        setup = {k: v for k, v in workspace["setup"].items()}
        setup["datasets"] = body["datasets"]
        saved = self.api.post(f"/api/account/workspace?revision={workspace['revision']}", json=setup)
        self.assertEqual(saved.status_code, 200, saved.text)
        data = self.api.get("/api/account/workspace").json()
        lab = next(r for r in data["forecast_rooms"] if r["room"] == "lab-1")
        self.assertEqual((lab["slots"], lab["kwh"]), (96, 24.0))
        self.assertEqual(len(data["forecast_series"]), 96)


class ForecastAndActions(GuidedSetup):
    """New accounts get a LightGBM forecast from their own readings and a switch-off loop with measured savings."""

    def readings(self, days, kw_after_class=2.2):
        start = at(9) - timedelta(days=days)
        rows = []
        for i in range(4 * 24 * days + 1):
            t = start + timedelta(minutes=15 * i)
            local = t.astimezone(IST)
            busy = local.weekday() == 0 and 9 <= local.hour < 16
            kw = 2.4 if busy else (kw_after_class if local.weekday() == 0 and 16 <= local.hour < 18 else 0.2)
            rows.append(f"lab-1,{t.isoformat()},{kw},{30 if busy else 0}")
        return "room,interval_end,kw,occupants\n" + "\n".join(rows)

    def save_readings(self, csv_text):
        workspace = self.api.get("/api/account/workspace").json()
        setup = dict(workspace["setup"])
        setup["datasets"] = {**setup["datasets"], "readings": csv_text}
        saved = self.api.post(f"/api/account/workspace?revision={workspace['revision']}", json=setup)
        self.assertEqual(saved.status_code, 200, saved.text)

    def test_two_days_of_readings_give_a_lightgbm_forecast(self):
        self.register()
        self.save_readings(self.readings(15))
        data = self.api.get("/api/account/workspace").json()
        lab = next(r for r in data["forecast_rooms"] if r["room"] == "lab-1")
        self.assertEqual((lab["method"], lab["slots"]), ("LightGBM", 96))
        self.assertLess(lab["mae_model"], 0.3)
        self.assertEqual(len(data["forecast_series"]), 96)
        self.assertTrue(next(c for c in data["checklist"] if c["key"] == "history")["done"])

    def test_partial_campus_forecast_and_missing_weekly_comparison(self):
        self.register()
        self.save_readings(self.readings(3))
        _, data = self.occupancy()
        lab, other = data["forecast_rooms"]
        self.assertEqual((lab["slots"], other["slots"]), (96, 0))
        self.assertIsNone(other["kwh"])
        self.assertIsNone(other["cost_inr"])
        self.assertEqual(data["forecast_totals"]["cost_inr"], lab["cost_inr"])
        self.assertTrue(all(p["baseline"] is None for p in data["forecast_series"]))

    def test_one_week_old_point_does_not_make_a_day_ahead_forecast(self):
        self.register()
        first = at(10, 15) - timedelta(days=7)
        self.save_readings(f"room,interval_end,kw\nlab-1,{first.isoformat()},1\nlab-1,{at(10).isoformat()},1")
        self.assertEqual(self.occupancy()[1]["forecast_series"], [])

    def test_no_double_count_of_savings_on_two_switch_offs(self):
        self.register()
        for minute, kw in [(0, 2.2), (15, 1.2), (30, 0.2)]:
            self.clock.return_value = at(17, minute)
            self.api.post("/api/account/rooms/count", json={"room": "lab-1", "occupants": 0, "kw": kw})
            if minute < 30:
                self.assertEqual(self.api.post("/api/account/actions", json=self.decision()).status_code, 200)
        data = self.occupancy()[1]
        self.assertEqual(sum(a["intervals"] for a in data["actions"]), 2)
        self.assertEqual(data["savings"]["measured_kwh"], 0.5)

    def test_switch_off_is_recorded_and_savings_measured(self):
        self.register()
        self.clock.return_value = at(17)
        self.api.post("/api/account/rooms/count", json={"room": "lab-1", "occupants": 0, "kw": 2.2})
        payload = self.decision()
        self.assertEqual(payload["equipment"], ["Workstations"])
        done = self.api.post("/api/account/actions", json=payload)
        self.assertEqual(done.status_code, 200, done.text)
        self.clock.return_value = at(17, 30)
        self.api.post("/api/account/rooms/count", json={"room": "lab-1", "occupants": 0, "kw": 0.2})
        data = self.api.get("/api/account/workspace").json()
        action, = data["actions"]
        self.assertEqual((action["status"], action["measured_kwh"]), ("Measuring", 0.5))
        self.assertEqual(data["savings"]["measured_kwh"], 0.5)
        self.assertEqual(self.api.post("/api/account/actions", json=payload).status_code, 409)
