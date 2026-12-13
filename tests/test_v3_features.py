"""Version 3.0: ablation, saving ranges, comfort-impact score, what-if simulator and the demand/payback case."""
import unittest

from backend.app import forecasting, planner
from tests.test_improvements import Base


class SavingRange(unittest.TestCase):
    EQUIPMENT = [{"label": "Workstations", "current_kw": 2.0, "essential": False},
                 {"label": "Networking", "current_kw": 0.4, "essential": True}]

    def test_range_brackets_expected_saving(self):
        history = {"days": 32, "returns": 3, "p_return": 4 / 34}
        r = planner.saving_range(self.EQUIPMENT, self.EQUIPMENT[0], 2.0, history, "Shut down now")
        self.assertLessEqual(r["low_kwh"], r["expected_kwh"])
        self.assertLessEqual(r["expected_kwh"], r["high_kwh"])
        self.assertEqual(r["high_kwh"], 4.0)
        self.assertGreater(r["p_return_high"], history["p_return"])

    def test_beta_quantile_is_sane(self):
        self.assertAlmostEqual(planner.beta_quantile(0, 0, 0.5), 0.5, places=2)
        self.assertLess(planner.beta_quantile(3, 29, 0.5), planner.beta_quantile(3, 29, 0.9))

    def test_comfort_score_ratings(self):
        self.assertEqual(planner.comfort_score(0)["rating"], "None")
        self.assertEqual(planner.comfort_score(0.59)["rating"], "Low")
        self.assertEqual(planner.comfort_score(5)["rating"], "High")

    def test_tariff_and_penalty_overrides_change_the_choice(self):
        high_penalty = planner.compare(self.EQUIPMENT, self.EQUIPMENT[0], 2.0, 0.118, penalty=500)
        self.assertEqual(high_penalty[0]["action"], "Keep running")
        default = planner.compare(self.EQUIPMENT, self.EQUIPMENT[0], 2.0, 0.118)
        self.assertEqual(default[0]["action"], "Shut down now")


class Ablation(unittest.TestCase):
    def test_schedule_inputs_reduce_error(self):
        a = forecasting.train()[1]["ablation"]
        self.assertLess(a["campus"]["with_schedule"]["mae_kw"], a["campus"]["without_schedule"]["mae_kw"])
        self.assertGreater(a["mae_increase_without_schedule"], 0)
        self.assertEqual(set(a["removed_features"]), {"timetable_scheduled", "instructional_day", "assessment_day"})


class WhatIf(Base):
    def test_requires_login(self):
        self.assertEqual(self.api.get("/api/what-if").status_code, 401)

    def test_defaults_match_the_worked_example(self):
        self.login()
        d = self.api.get("/api/what-if").json()
        self.assertEqual({p["action"]: p["kwh"] for p in d["plans"]}, {"Shut down now": 0.8, "Defer 15 min": 1.3, "Keep running": 4.8})
        self.assertEqual(d["selected"], "Shut down now")
        self.assertIn("Networking", [x["label"] for x in d["excluded"]])

    def test_high_return_risk_keeps_running(self):
        self.login()
        self.assertEqual(self.api.get("/api/what-if", params={"p_return": 0.6}).json()["selected"], "Keep running")

    def test_essential_room_is_excluded(self):
        self.login()
        d = self.api.get("/api/what-if", params={"room": "server-c"}).json()
        self.assertIsNone(d["plans"])
        self.assertEqual(d["selected"], "Keep running")

    def test_business_case_and_demand(self):
        self.login()
        d = self.api.get("/api/what-if", params={"labs": 0, "classrooms": 0}).json()
        self.assertEqual(d["campus"]["annual_kwh"], 0)
        self.assertIsNone(d["campus"]["payback_months"])
        d = self.api.get("/api/what-if").json()
        self.assertGreater(d["campus"]["payback_months"], 0)
        self.assertLessEqual(d["demand"]["peak_after_kw"], d["demand"]["peak_kw"])
        self.assertAlmostEqual(d["demand"]["peak_kva"], d["demand"]["peak_kw"] / d["demand"]["power_factor"], places=1)

    def test_validation(self):
        self.login()
        self.assertEqual(self.api.get("/api/what-if", params={"room": "nope"}).status_code, 404)
        self.assertEqual(self.api.get("/api/what-if", params={"tariff": 0}).status_code, 422)

    def test_recommendation_carries_range_and_comfort(self):
        self.login()
        o = self.api.get("/api/overview").json()
        self.api.post("/api/simulation/jump", json={"run": o["run"], "clock": o["clock"], "until": "16:30"})
        rec = self.api.get("/api/optimization").json()["pending"][0]
        self.assertEqual(rec["saving_range"]["high_kwh"], 4.0)
        self.assertLess(rec["saving_range"]["low_kwh"], 4.0)
        self.assertEqual(rec["plans"][0]["comfort_impact"]["rating"], "Low")


if __name__ == "__main__":
    unittest.main()


class Insights(Base):
    def test_insights_require_login(self):
        self.assertEqual(self.api.get("/api/insights").status_code, 401)
        self.assertEqual(self.api.get("/api/brick").status_code, 401)

    def test_waste_by_cause_adds_up_and_spares_essential_rooms(self):
        self.login()
        w = self.api.get("/api/insights").json()["waste"]
        for r in w["rooms"]:
            self.assertAlmostEqual(sum(r["causes"].values()), r["kwh"], delta=0.05)
        self.assertEqual(next(r for r in w["rooms"] if r["room"] == "server-c")["kwh"], 0)
        self.assertGreater(w["totals"]["after_hours"]["kwh"], 0)

    def test_anomalies_heatmap_work_orders(self):
        self.login()
        d = self.api.get("/api/insights").json()
        for a in d["anomalies"]["items"]:
            self.assertGreater(abs(a["actual_kw"] - a["predicted_kw"]), 0)
        self.assertEqual(len(d["heatmap"]["rows"]), 7)
        self.assertTrue(all(len(r["kw"]) == 24 for r in d["heatmap"]["rows"]))
        self.assertTrue(all(w["body"] for w in d["work_orders"]["items"]))

    def test_brick_model(self):
        self.login()
        g = self.api.get("/api/brick").json()["@graph"]
        self.assertTrue(any(n["@type"] == "brick:Server_Room" for n in g))
        self.assertTrue(any(n.get("wattwise:essential") is True for n in g))

    def test_forecast_peak_and_calibration(self):
        self.login()
        f = self.api.get("/api/forecasting", params={"room": "lab-a"}).json()
        self.assertLessEqual(f["peak"]["lo_kw"], f["peak"]["kw"])
        self.assertLessEqual(f["peak"]["kw"], f["peak"]["hi_kw"])
        for r in f["evaluation"]["rooms"].values():
            self.assertGreaterEqual(r["interval_coverage_80"], r["interval_coverage_80_uncalibrated"])


class CampusSchedule(Base):
    def jump(self, until):
        o = self.api.get("/api/overview").json()
        self.api.post("/api/simulation/jump", json={"run": o["run"], "clock": o["clock"], "until": until})

    def test_staff_constraint_spreads_switch_offs(self):
        self.login()
        self.jump("13:00")
        one = self.api.get("/api/campus-plan", params={"staff": 1}).json()
        self.assertGreaterEqual(len(one["rows"]), 2)
        self.assertLessEqual(one["constraints"]["max_used_per_slot"], 1)
        two = self.api.get("/api/campus-plan", params={"staff": 2}).json()
        self.assertGreaterEqual(two["totals"]["saving_kwh"], one["totals"]["saving_kwh"])
        self.assertLessEqual(two["totals"]["expected_cost_inr"], one["totals"]["expected_cost_inr"])
        self.assertTrue(any(e["room"] == "server-c" for e in one["excluded"]))

    def test_lab_a_schedule_matches_the_worked_example(self):
        self.login()
        self.jump("16:30")
        d = self.api.get("/api/campus-plan").json()
        lab = next(r for r in d["rows"] if r["room"] == "lab-a")
        self.assertEqual(lab["saving_kwh"], 4.0)
        self.assertEqual(lab["switch_off"][11:16], "16:30")
        self.assertTrue(any(e["room"] == "class-b" and "Occupied" in e["reason"] for e in d["excluded"]))

    def test_greedy_fallback_without_ortools(self):
        from backend.app import campus_plan
        rooms = [{"room": r, "kw": kw, "options": [{"k": 0, "time": "t0", "cost": 1.0}, {"k": 1, "time": "t1", "cost": 2.0},
                                                    {"k": 2, "time": None, "cost": 9.0}]} for r, kw in (("a", 2.0), ("b", 1.0))]
        choice = campus_plan._greedy(rooms, 1)
        self.assertEqual(choice, {"a": 0, "b": 1})


class ViewerRole(Base):
    VIEWER = {"campus_id": "BMSIT-DEMO-VIEWER-01", "password": "WattWise-Viewer-2026"}

    def test_viewer_reads_but_cannot_change(self):
        r = self.api.post("/api/auth/login", json=self.VIEWER)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["role"], "Campus Facilities Viewer")
        self.api.headers["X-CSRF-Token"] = r.json()["csrf"]
        for path in ("/api/overview", "/api/optimization", "/api/insights", "/api/what-if", "/api/campus-plan"):
            self.assertEqual(self.api.get(path).status_code, 200, path)
        o = self.api.get("/api/overview").json()
        clock = {"run": o["run"], "clock": o["clock"]}
        self.assertEqual(self.api.post("/api/simulation/advance", json=clock).status_code, 403)
        self.assertEqual(self.api.post("/api/simulation/reset", json=clock).status_code, 403)
        self.assertEqual(self.api.post("/api/recommendations/x/decision", json={"decision": "approve"}).status_code, 403)
        self.assertEqual(self.api.get("/api/overview").json()["clock"], o["clock"])


class Consolidation(Base):
    def test_moves_only_into_free_rooms_of_the_same_block(self):
        from backend.app import college, consolidation
        p = consolidation.plan(1.0)
        busy = {}
        for r in college.timetable():
            for room in r["rooms"]:
                busy.setdefault((r["weekday"], room), []).append((r["start_min"], r["end_min"], r["id"]))
        for m in p["moves"]:
            self.assertEqual(consolidation.block(m["from"]), consolidation.block(m["to"]))
            self.assertNotEqual(m["from"], m["to"])
        for d in p["days"]:
            self.assertEqual(len(d["rooms_after"]) + len(d["freed"]), len(d["rooms_now"]))
        self.assertAlmostEqual(p["weekly"]["kwh"], p["room_days_freed_per_week"] * 1.0, places=3)

    def test_endpoint(self):
        self.login()
        d = self.api.get("/api/consolidation").json()
        self.assertIn("moves", d)
        self.assertGreaterEqual(d["overhead_kwh_per_room_day"], 0)
