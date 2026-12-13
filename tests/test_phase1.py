"""Phase 1 regressions for the planner, analyst decisions, readings and calendar."""
import json
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from unittest.mock import patch

from backend.app import account_model, accounts, college, detection, ingestion, live, planner
from backend.app.storage import transaction
from tests.test_guided_setup import IST, at, wizard_body
from tests.test_improvements import Base


class DemoPlans(Base):
    def setUp(self):
        super().setUp()
        self.login()
        self.state = self.api.get("/api/optimization").json()

    def jump(self, until):
        body = {k: self.state[k] for k in ("run", "clock")}
        response = self.api.post("/api/simulation/jump", json={**body, "until": until})
        self.assertEqual(response.status_code, 200, response.text)
        self.state = response.json()

    def lab(self):
        return self.api.get("/api/rooms/lab-a").json()

    def choose(self, decision="approve"):
        result = self.api.post(f"/api/recommendations/{self.rid}/decision", json={"decision": decision})
        self.assertEqual(result.status_code, 200, result.text)
        return result.json()["outcome"]

    def event(self):
        events = self.api.get("/api/actions").json()
        rows = [e for e in events if e["recommendation"] == self.rid]
        self.assertEqual(len(rows), 1)
        return rows[0]

    def prepare(self, defer=False):
        if defer:
            # Front-load the risk of people returning. Use the real planner to rank all options.
            with patch.object(detection, "compare", lambda eq, d, h, p: planner.compare(eq, d, h, .4, .8)):
                self.jump("16:30")
        else:
            self.jump("16:30")
        recs = self.api.get("/api/optimization").json()["pending"]
        rec = next(r for r in recs if r["room"] == "lab-a")
        self.assertEqual(rec["selected_action"], "Defer 15 min" if defer else "Shut down now")
        self.rid = rec["id"]
        return rec

    def test_defer_executes_once_at_next_boundary_and_credits_only_later_readings(self):
        rec = self.prepare(True)
        self.assertEqual(self.choose(), "deferred")
        self.assertEqual(self.choose(), "deferred")
        self.assertEqual(self.lab()["status"], "Deferred")
        self.assertIsNone(self.event()["executed_at"])
        self.assertEqual(self.event()["saved_kwh"], 0)
        self.jump("16:45")
        event = self.event()
        self.assertEqual(event["outcome"], "executed")
        self.assertEqual(event["approved_at"][11:16], "16:30")
        self.assertEqual(event["executed_at"], event["execute_at"])
        self.assertEqual(event["executed_at"][11:16], "16:45")
        self.assertEqual(event["intervals"], [])
        self.assertEqual(self.choose(), "executed")
        self.jump("17:00")
        self.assertEqual(self.event()["saved_kwh"], .5)
        self.jump("18:45")
        self.assertEqual(self.event()["saved_kwh"], rec["estimated_kwh"])
        self.assertEqual(len(self.event()["intervals"]), 7)

    def test_deferred_approval_cancelled_on_occupancy_change(self):
        self.prepare(True)
        self.assertEqual(self.choose(), "deferred")
        body = {k: self.state[k] for k in ("run", "clock")}
        response = self.api.post("/api/simulation/occupancy", json={**body, "room": "lab-a", "occupants": 1})
        self.assertEqual(response.status_code, 200)
        self.jump("17:00")
        self.assertEqual(self.event()["outcome"], "blocked")
        self.assertIsNone(self.event()["executed_at"])
        self.assertEqual(self.event()["intervals"], [])

    def test_deferred_plan_rechecks_meter_even_during_jump(self):
        self.prepare(True)
        self.choose()
        with transaction(True) as db:
            db.execute("UPDATE readings SET kw=NULL WHERE run=? AND room='lab-a' AND time=?",
                       (self.state["run"], self.state["clock"]))
        self.jump("17:00")
        self.assertEqual(self.event()["outcome"], "blocked")
        self.assertIn("scheduled execution", self.event()["reason"])
        self.assertEqual(self.event()["saved_kwh"], 0)

    def test_reordered_plans_do_not_change_estimates_or_execution(self):
        rec = self.prepare()
        with transaction(True) as db:
            db.execute("UPDATE recommendations SET plans=? WHERE id=?", (json.dumps(rec["plans"][::-1]), self.rid))
        shown = self.api.get(f"/api/recommendations/{self.rid}").json()
        self.assertEqual(shown["selected_action"], "Shut down now")
        self.assertEqual(shown["estimated_kwh"], 4)
        self.assertEqual(self.choose(), "executed")
        self.assertEqual(self.event()["estimated_kwh"], 4)
        self.assertEqual(self.event()["saved_kwh"], 0)
        self.jump("16:45")
        self.assertEqual(self.event()["saved_kwh"], .5)

    def test_ambiguous_selection_blocks_execution(self):
        rec = self.prepare()
        rec["plans"][1]["selected"] = True
        with transaction(True) as db:
            db.execute("UPDATE recommendations SET plans=? WHERE id=?", (json.dumps(rec["plans"]), self.rid))
        self.assertEqual(self.choose(), "blocked")
        self.assertIsNone(self.event()["executed_at"])
        self.assertEqual(self.event()["estimated_kwh"], 0)

    def test_keep_plan_never_switches_equipment(self):
        rec = self.prepare()
        eq = rec["evidence"]["equipment"]
        device = next(d for d in eq if d["id"] == rec["equipment"])
        keep = planner.compare(eq, device, 2, .9, penalty=500)
        self.assertEqual(keep[0]["action"], "Keep running")
        with transaction(True) as db:
            db.execute("UPDATE recommendations SET plans=? WHERE id=?", (json.dumps(keep), self.rid))
        self.assertEqual(self.choose(), "kept")
        self.jump("17:00")
        self.assertEqual(self.lab()["status"], "Kept running")
        self.assertEqual(self.event()["intervals"], [])
        self.assertIsNone(self.event()["executed_at"])

    def test_monitor_then_reject_is_consistent_across_views(self):
        self.jump("16:15")
        self.assertIn("second qualifying", self.lab()["flag"]["stage"])
        self.prepare()
        self.assertEqual(self.choose("reject"), "rejected")
        self.jump("16:45")
        data = self.api.get("/api/optimization").json()
        case = next(c for c in data["cases"] if c["room"] == "lab-a")
        self.assertFalse(case["actionable"])
        self.assertEqual(case["status"], "Rejected")
        self.assertEqual(self.lab()["flag"]["stage"], case["stage"])
        self.assertIn("rejected", case["stage"])
        self.assertFalse(any(r["room"] == "lab-a" for r in data["pending"]))

    def test_no_zero_benefit_proposal_at_last_interval(self):
        self.jump("18:15")
        opt = self.api.get("/api/optimization").json()
        self.assertFalse(any(p["room"] == "lab-a" for p in opt["pending"]))
        self.assertEqual(self.lab()["status"], "Kept running")
        self.assertIn("No beneficial", self.lab()["flag"]["stage"])


class AnalystDecisions(Base):
    def setUp(self):
        super().setUp()
        self.clock = self.enterContext(patch.object(live, "now", return_value=at(17)))
        response = self.api.post("/api/auth/register", json=wizard_body())
        self.assertEqual(response.status_code, 200, response.text)
        self.api.headers["X-CSRF-Token"] = response.json()["csrf"]

    def put(self, hour=17, minute=0, kw=2.2, people=0, room="lab-1", expected=200):
        self.clock.return_value = at(hour, minute)
        result = self.api.post("/api/account/rooms/count", json={"room": room, "occupants": people, "kw": kw})
        self.assertEqual(result.status_code, expected, result.text)

    def read(self):
        return self.api.get("/api/account/workspace").json()

    def choice(self, decision="switched_off"):
        f = self.read()["flags"][0]
        return {"room": f["room"], "decision": decision, "interval_end": f["interval_end_utc"],
                "reading_revision": f["reading_revision"], "equipment": [d["equipment"] for d in f["switch_off"]]}

    def submit(self, body):
        return self.api.post("/api/account/actions", json=body).status_code

    def test_reading_identity_required_and_same_slot_replacement_rejected(self):
        self.put()
        old = self.choice()
        self.assertEqual(self.submit({"room": "lab-1", "decision": "switched_off"}), 422)
        self.put(minute=1, kw=2.8)
        fresh = self.choice()
        self.assertEqual(old["interval_end"], fresh["interval_end"])
        self.assertNotEqual(old["reading_revision"], fresh["reading_revision"])
        self.assertEqual(self.submit(old), 409)
        self.assertEqual(self.submit({**old, "decision": "dismissed"}), 409)
        self.assertEqual(self.read()["actions"], [])
        self.assertEqual(self.submit(fresh), 200)

    def test_later_meter_and_occupant_updates_invalidate_decisions(self):
        self.put()
        old = self.choice()
        self.put(minute=15)
        self.assertEqual(self.submit(old), 409)
        self.assertEqual(self.submit({**old, "decision": "dismissed"}), 409)
        current = self.choice()
        self.put(minute=16, kw=None, people=1)
        self.assertEqual(self.submit(current), 409)
        self.assertEqual(self.read()["actions"], [])

    def test_equipment_checked_and_competing_decisions_serialized(self):
        self.put()
        choice = self.choice()
        self.assertEqual(choice["equipment"], ["Workstations"])
        for targets in ([], ["Network switch"], ["Unknown"], ["Workstations"] * 2):
            self.assertEqual(self.submit({**choice, "equipment": targets}), 409)
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(self.submit, [choice, {**choice, "decision": "dismissed"}]))
        self.assertEqual(sorted(results), [200, 409])
        self.assertEqual(len(self.read()["actions"]), 1)

    def test_room_without_eligible_equipment_is_review_only(self):
        self.put(room="room-2")
        body = self.choice()
        self.assertFalse(body["equipment"])
        self.assertEqual(self.submit(body), 409)
        self.assertEqual(self.submit({**body, "decision": "dismissed"}), 200)
        self.assertEqual(self.read()["actions"][0]["status"], "Dismissed")

    def test_rebound_offsets_savings_and_missing_data_is_visible(self):
        self.put()
        self.assertEqual(self.submit(self.choice()), 200)
        self.put(minute=15, kw=.2)
        self.assertEqual(self.read()["savings"]["measured_kwh"], .5)
        self.put(minute=30, kw=4.2)
        self.assertEqual(self.read()["savings"]["measured_kwh"], 0)
        self.put(minute=45, kw=4.2)
        self.clock.return_value = at(21)
        data = self.read()
        action = data["actions"][0]
        self.assertEqual((action["intervals"], action["missing_intervals"], action["status"]), (3, 13, "Incomplete"))
        self.assertEqual(data["savings"], {"measured_kwh": -.5, "measured_inr": -4, "measured_co2_kg": -.355})

    def test_partial_first_interval_and_next_switch_never_double_count(self):
        self.put(minute=14)
        self.assertEqual(self.submit(self.choice()), 200)
        self.put(minute=15, kw=.2)
        self.assertEqual(self.read()["actions"][0]["intervals"], 0)
        self.put(minute=30, kw=1.2)
        self.assertEqual(self.submit(self.choice()), 200)
        self.put(minute=45, kw=.2)
        actions = self.read()["actions"]
        self.assertEqual([a["intervals"] for a in actions], [1, 1])
        self.assertEqual([a["measured_kwh"] for a in actions], [.25, .25])

    def test_revision_change_and_off_equipment_invalidate_flag(self):
        self.put()
        old = self.choice()
        data = self.read()
        setup = data["setup"]
        setup["datasets"]["equipment"] = setup["datasets"]["equipment"].replace(
            "2.0,2.0,on,false,true", "2.0,2.0,off,false,true")
        result = self.api.post("/api/account/workspace", params={"revision": data["revision"]}, json=setup)
        self.assertEqual(result.status_code, 200, result.text)
        self.assertEqual(self.submit(old), 409)
        flag = self.choice()
        self.assertNotEqual(old["reading_revision"], flag["reading_revision"])
        self.assertEqual(flag["equipment"], [])
        self.assertEqual(self.submit(flag), 409)

    def test_mixed_forecast_uses_one_common_day_and_excludes_an_incomplete_room(self):
        series = [f"lab-1,{(at(17) - i * account_model.STEP).isoformat()},1" for i in range(192)]
        week = at(17) - timedelta(days=7)
        series += [f"room-2,{(week + i * account_model.STEP).isoformat()},2" for i in range(1, 97)]
        for expected, slots in [(72, 96), (24, 0)]:
            data = self.read()
            setup = data["setup"]
            setup["datasets"]["readings"] = "room,interval_end,kw\n" + "\n".join(series)
            result = self.api.post("/api/account/workspace", params={"revision": data["revision"]}, json=setup)
            self.assertEqual(result.status_code, 200, result.text)
            data = self.read()
            self.assertEqual([r["slots"] for r in data["forecast_rooms"]], [96, slots])
            self.assertEqual(len(data["forecast_series"]), 96)
            self.assertEqual(data["forecast_totals"]["kwh"], expected)
            self.assertEqual(data["forecast_totals"]["cost_inr"], expected * 8)
            self.assertEqual(data["forecast_issued"], at(17).isoformat())
            self.assertTrue(all(p["baseline"] is None for p in data["forecast_series"]))
            series.pop()

    def test_delete_removes_own_recovery_and_confirmation_rows(self):
        owner = wizard_body()["email"].upper()
        with transaction(True) as db:
            token = db.execute("SELECT token FROM sessions WHERE campus_id=?", (owner,)).fetchone()[0]
            self.assertIsNotNone(db.execute("SELECT 1 FROM session_confirmed WHERE token=?", (token,)).fetchone())
            db.execute("INSERT INTO session_confirmed VALUES ('other-fixture', ?)", (at(18).isoformat(),))
        removed = self.api.post("/api/account/delete", json={"email": owner})
        self.assertEqual(removed.status_code, 200)
        with transaction() as db:
            self.assertIsNone(db.execute("SELECT 1 FROM account_recovery WHERE campus_id=?", (owner,)).fetchone())
            self.assertIsNone(db.execute("SELECT 1 FROM session_confirmed WHERE token=?", (token,)).fetchone())
            self.assertIsNotNone(db.execute("SELECT 1 FROM session_confirmed WHERE token='other-fixture'").fetchone())

    def test_capacity_applies_to_manual_device_and_csv_readings(self):
        self.put(people=31, expected=422)
        key = self.api.post("/api/account/devices/key?room=lab-1").json()["key"]
        sent = self.api.post("/api/campus/readings", json={"interval_end": at(17).isoformat(), "occupants": 31},
                             headers={"X-Device-Key": key})
        self.assertEqual(sent.status_code, 422)
        payload = wizard_body("second@example.org")
        payload["datasets"]["readings"] = f"room,interval_end,kw,occupants\nlab-1,{at(17).isoformat()},2.2,31"
        self.assertEqual(self.api.post("/api/auth/register", json=payload).status_code, 422)


class MeasurementWindow(unittest.TestCase):
    def test_exact_class_start_excludes_the_last_partial_interval(self):
        schedule = {"timetable": [{"room": "a", "weekday": "Monday", "start": "17:22"}]}
        until = accounts._measurement_end(at(17), schedule, "a", IST)
        self.assertEqual(until, at(17, 22))
        reading = lambda stamp: {"room": "a", "interval_end": stamp.isoformat(), "kw": .2}
        action = {"room": "a", "decision": "switched_off", "equipment": "[]", "decided": at(17).isoformat(),
                  "interval_end": at(17).isoformat(), "kw_before": 2.2, "until": until.isoformat()}
        with patch.object(live, "now", return_value=at(18)):
            rows = [reading(at(17, 15)), reading(at(17, 30))]
            outcome = accounts.measure_actions([action], rows, {}, 8, .71)[0]
            self.assertEqual((outcome["intervals"], outcome["measured_kwh"], outcome["status"]), (1, .5, "Measured"))
            self.assertEqual(accounts.measure_actions([action], [], {}, 8, .71)[0]["status"], "No follow-up readings")
            action["decided"] = at(17, 1).isoformat()
            self.assertEqual(accounts.measure_actions([action], rows, {}, 8, .71)[0]["status"], "No full intervals")

    def test_midnight_and_closed_day(self):
        schedule = {"timetable": [{"room": "a", "weekday": "Tuesday", "start": "00:05"}]}
        start = at(23, 45)
        self.assertEqual(accounts._measurement_end(start, schedule, "a", IST), start + timedelta(minutes=20))
        schedule["calendar"] = [{"date": "2026-12-15", "type": "holiday", "event": "Closed"}]
        self.assertEqual(accounts._measurement_end(start, schedule, "a", IST), start + timedelta(hours=4))


class ForecastIntegrity(unittest.TestCase):
    issue = at(17)
    key = ("fixture@example.org", 4)

    def setUp(self):
        self.addCleanup(account_model.forget, self.key[0])

    def rows(self, count=192, stride=1, room="a"):
        return [{"room": room, "interval_end": (self.issue - account_model.STEP * i * stride).isoformat(),
                 "kw": 1 if (i % 96) < 48 else 4} for i in range(count)]

    def fit(self, rows, tables=None):
        return account_model.forecast(self.key, tables or {}, rows, IST, accounts.in_class, accounts.closed_day)

    def test_sparse_history_and_single_gap_do_not_qualify(self):
        self.assertIsNone(self.fit(self.rows(191)))
        self.issue += timedelta(minutes=1)
        self.assertIsNone(self.fit(self.rows()))
        self.issue -= timedelta(minutes=1)
        self.assertIsNone(self.fit(self.rows(192, stride=4)))
        rows = self.rows(193)
        del rows[95]
        self.assertIsNone(self.fit(rows))

    def test_each_room_must_cover_the_campus_issue_time(self):
        rows = self.rows() + self.rows(193, room="b")[1:]
        result = self.fit(rows)
        self.assertEqual(set(result["rooms"]), {"a"})
        pts = result["rooms"]["a"]["points"]
        self.assertEqual(len(pts), 96)
        self.assertEqual(pts[0]["time"], at(17, 15).isoformat())
        self.assertEqual(pts[-1]["time"], (self.issue + timedelta(days=1)).isoformat())

    def test_equal_total_replacement_refits_only_changed_room_and_matches_cold_model(self):
        import lightgbm as lgb
        rows = self.rows() + self.rows(room="b")
        other = [{**r, "kw": 5 - r["kw"]} if r["room"] == "a" else r for r in rows]
        self.assertEqual(sum(r["kw"] for r in rows), sum(r["kw"] for r in other))
        with patch.object(lgb, "train", wraps=lgb.train) as fit:
            first = self.fit(rows)
            self.assertEqual(fit.call_count, 4)
            self.assertEqual(first, self.fit(rows[::-1]))
            self.assertEqual(fit.call_count, 4)
            updated = self.fit(other)
            self.assertEqual(fit.call_count, 6)
            self.assertNotEqual(first["rooms"]["a"]["points"], updated["rooms"]["a"]["points"])
            self.assertEqual(first["rooms"]["b"], updated["rooms"]["b"])
            account_model.forget(self.key[0])
            self.assertEqual(updated, self.fit(other))
            self.assertEqual(fit.call_count, 10)
            self.fit(other, {"calendar": [{"date": "2026-12-14", "type": "holiday", "event": "Closed"}]})
            self.assertEqual(fit.call_count, 14)

    def test_weekly_fallback_requires_exactly_96_distinct_target_slots(self):
        tables = {"rooms": [{"room": "a", "name": "Room", "capacity": 30, "type": "lab"}], "readings": self.rows(1)}
        points = [{"room": "a", "interval_end": (self.issue + account_model.STEP * i).isoformat(), "baseline_kw": 2}
                  for i in range(1, 97)]

        def summarize(projection):
            with patch.object(live, "now", return_value=self.issue):
                return accounts.insights(tables, {"tariff": 8, "emissions": .71}, [], tables["readings"], {},
                                         projection, [], IST, "sensor", [], self.key)

        for invalid in (points[:-1], points[1:] + [points[-1]], points + [points[0]]):
            data = summarize(invalid)
            self.assertEqual(data["forecast_series"], [])
            self.assertIsNone(data["forecast_issued"])
            self.assertIsNone(data["forecast_rooms"][0]["kwh"])
        data = summarize(points)
        self.assertEqual(data["forecast_rooms"][0]["method"], "Weekly baseline")
        self.assertEqual(data["forecast_totals"]["kwh"], 48)
        self.assertEqual(data["forecast_issued"], self.issue.isoformat())
        self.assertEqual(len(data["forecast_series"]), 96)


class QuarantineAndTimetable(Base):
    def test_invalid_keys_and_values_are_not_logged_or_echoed(self):
        self.login()
        private = "private-person-123"
        rows = [{"room": "lab-a", "mac": private}, {"room": private}, {private: 2}, private,
                {"room": "lab-a", "interval_end": "2026-01-05T12:00:00+05:30", "kw": 90234124}]
        result = self.api.post("/api/ingest/readings", json=rows)
        self.assertEqual(result.status_code, 200, result.text)
        self.assertEqual(result.json()["quarantined"], 5)
        self.assertNotIn(private, result.text)
        with transaction(True) as db:
            stored = [dict(r) for r in db.execute("SELECT * FROM quarantine")]
            self.assertEqual(len(stored), 5)
            self.assertTrue(all(r["raw"] is None for r in stored))
            self.assertNotIn(private, str(stored))
            self.assertNotIn("90234124", str(stored))
            db.execute("INSERT INTO quarantine VALUES (?,?,?,?,?,?)", (at(17).isoformat(), "fixture", 2,
                                                                       private, private, private))
        report = self.api.get("/api/data-quality").json()
        self.assertNotIn(private, str(report))
        self.assertTrue(all("raw" not in row for row in report["ingested"]["recent_quarantine"]))
        with transaction(True) as db:
            ingestion.redact_legacy(db)
            ingestion.redact_legacy(db)
            stored = [dict(r) for r in db.execute("SELECT * FROM quarantine")]
            self.assertEqual(len(stored), 6)
            self.assertNotIn(private, str(stored))

    def test_sample_mac_does_not_reach_quarantine_or_reports(self):
        self.login()
        response = self.api.post("/api/data-quality/sample")
        self.assertEqual((response.json()["accepted"], response.json()["quarantined"]), (4, 3))
        with transaction() as db:
            self.assertEqual(db.execute("SELECT COUNT(raw) FROM quarantine").fetchone()[0], 0)
        self.assertNotIn("aa:bb:cc:dd:ee:ff", self.api.get("/api/data-quality").text)

    def test_holiday_sunday_unverified_and_regular_dates(self):
        self.login()
        path = "/api/college/timetable"
        for day in ("2026-12-25", "2026-12-13", "2031-01-06"):
            data = self.api.get(path, params={"on": day}).json()
            self.assertEqual(data["count"], 0)
            self.assertEqual(data["rows"], [])
            self.assertTrue(data["message"])
        self.assertEqual(self.api.get(path, params={"on": "2026-12-14"}).json()["count"], 86)
        self.assertEqual(self.api.get(path).json()["count"], 445)
        self.assertEqual(self.api.get(path, params={"on": "2026-02-30"}).status_code, 422)

    def test_room_matching_and_search_normalization(self):
        rooms = college.filter_timetable(room="307")
        self.assertTrue(rooms)
        self.assertTrue(all("307" in row["rooms"] and row["kind"] != "activity" for row in rooms))
        self.assertFalse(college.filter_timetable(room="30"))
        self.assertEqual(college.filter_timetable(q=" CN  Lab "), college.filter_timetable(q="cn-lab"))
        self.assertTrue(college.filter_timetable(q="CSE 5-A"))
        self.assertTrue(college.filter_timetable(q="lab cr 202"))
