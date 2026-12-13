"""Accounting invariants, frozen views, scoped reads and question templates."""
import csv
from datetime import date, timedelta
import io
import json
import random
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.app import accounts, impact, impact_views, live
from backend.app.impact_questions import answer
from backend.app.main import app
from scripts.benchmark_impact import setup
from scripts.impact_sample import END, fixture, sample
from tests.test_guided_setup import wizard_body
from tests.test_improvements import Base


class ImpactTests(unittest.TestCase):
    def test_signed_missing_zero_rebound_and_overlap(self):
        data = fixture(1, 1)
        rows, actions = data[2]["readings"], data[3]
        actions[0]["decided"] = (END - 2 * impact.STEP).isoformat()
        rows[0]["kw"], rows[1]["kw"] = "4.2", "0.2"
        self.assertEqual(impact.calculate(*data)["follow_up"]["net"]["kwh"], 0)
        rows[1]["kw"] = ""
        f = impact.calculate(*data)["follow_up"]
        self.assertEqual((f["net"]["kwh"], f["intervals"], f["missing"]), (-.5, 1, 1))
        rows[0]["kw"] = ""
        self.assertIsNone(impact.calculate(*data)["follow_up"]["net"])
        rows[0]["kw"], rows[1]["kw"] = "1.2", ".2"
        actions.insert(0, dict(actions[0], id="other", decided=(END - impact.STEP).isoformat(), kw_before=.2))
        f = impact.calculate(*data)["follow_up"]
        self.assertEqual((f["intervals"], f["net"]["kwh"]), (2, .25))

    def test_meter_rank_threshold_and_dismissal(self):
        data = fixture(2, 1)
        rows = data[2]["readings"]
        data[3].clear()
        for r in rows:
            r["kw"] = "0.35"
        self.assertEqual(impact.calculate(*data)["waste"]["kwh"], 0)
        rows[0]["kw"], rows[1]["kw"] = "1.20", "3.20"
        r = impact.calculate(*data)
        self.assertEqual(r["rooms"][0]["room"], "R002")
        self.assertEqual((r["waste"]["kwh"], r["peak"]["kw"]), (1, 4.4))
        data[3].append(dict(id="x", room="R002", decision="dismissed", equipment="[]", decided=END.isoformat(),
                            until=END.isoformat(), interval_end=END.isoformat()))
        self.assertEqual(impact.calculate(*data)["waste"]["inr"], 1.8)
        data[0]["tariff"] = 9.99
        changed = impact.calculate(*data)
        self.assertEqual(changed["waste"]["inr"], 2.5)
        self.assertNotEqual(changed["factors"]["version"], r["factors"]["version"])

    def test_partial_local_boundaries_and_complete_slots(self):
        data = list(fixture(2, 1))
        data[5] -= timedelta(minutes=31)
        report = impact.calculate(*data)
        self.assertEqual(report["coverage"]["expected"], 2 * 93)
        self.assertTrue(report["partial"])
        self.assertEqual(report["peak"]["complete_slots"], 92)
        for row in data[2]["readings"]:
            if row["room"] == "R002":
                row["kw"] = None
        self.assertIsNone(impact.calculate(*data)["peak"])

    def test_no_power_zero_power_and_invalid_ranges(self):
        args = list(fixture(1, 1))
        args[3].clear()
        args[2]["readings"] = []
        r = impact.calculate(*args)
        self.assertIsNone(r["usage"])
        self.assertIn("Add a meter", impact_views.readiness(r["rooms"][0]))
        args[2]["readings"].append(dict(room="R001", kw="0", interval_end=END.isoformat()))
        self.assertEqual(impact.calculate(*args)["usage"]["inr"], 0)
        for day in [END.date() + timedelta(days=1), END.date() - timedelta(days=31)]:
            args[6] = day
            with self.assertRaises(impact.HTTPException):
                impact.calculate(*args)

    def test_occupancy_basis_and_eligible_opportunity(self):
        args = list(fixture(1, 1))
        args[3].clear()
        args[5] -= impact.STEP
        args[2]["readings"].pop(0)
        args[2]["readings"][0]["kw"] = "5"
        flags = [dict(room="R001", kw=5, interval_end_utc=args[5].isoformat(), occupancy_source="Device",
                      switch_off=[dict(kw=2)])]
        args[4] = flags * 2
        self.assertEqual(impact.calculate(*args)["opportunity"]["kwh"], .5)
        flags[0]["occupancy_source"] = "Timetable estimate"
        self.assertIsNone(impact.calculate(*args)["opportunity"])
        args[0]["occupancy_mode"] = "timetable"
        for row in args[2]["readings"]:
            row.pop("occupants")
        self.assertGreater(impact.calculate(*args)["rooms"][0]["estimated"], 0)

    def test_summary_matches_independent_integer_reference(self):
        rng = random.Random(31)
        for _ in range(50):
            args = fixture(3, 1)
            args[3].clear()
            expected = loss = 0
            for row in args[2]["readings"]:
                mw = rng.randrange(5001)
                row.update(kw=str(mw / 1000), occupants="0")
                expected += mw
                loss += mw - 200 if mw > 350 else 0
            r = impact.calculate(*args)
            for label, value in [("usage", expected), ("waste", loss)]:
                self.assertEqual(r[label]["kwh"], ((value + 20) // 40) / 100)
                self.assertEqual(r[label]["inr"], ((value * 18 + 50) // 100) / 100)

    def test_csv_reconciliation_and_escaping(self):
        r = sample()
        r["rooms"][0]["name"] = '  =2+2,<em>bad</em>'
        rows = list(csv.DictReader(io.StringIO(impact_views.csv_bytes(r).decode("utf-8-sig"))))
        self.assertEqual({x["snapshot"] for x in rows}, {r["snapshot"]})
        for index, item in enumerate([r["usage"], r["waste"], None, r["follow_up"]["net"]]):
            self.assertEqual(rows[index]["kwh"], str(item["kwh"]) if item else "")
            self.assertEqual(rows[index]["inr"], str(item["inr"]) if item else "")
        self.assertTrue(next(x["name"] for x in rows if "=2+2" in x["name"]).startswith("'"))
        self.assertNotIn("<em>bad", impact_views.dashboard(r))
        self.assertEqual(impact_views.csv_bytes(r), impact_views.csv_bytes(r))

    def test_daylight_saving_local_day_lengths(self):
        zone = accounts.campus_zone("Australia/Melbourne")
        for day, slots in [(date(2026, 4, 5), 100), (date(2026, 10, 4), 92)]:
            _, _, left, right = impact.period(day, day, zone, END)
            self.assertEqual((right - left) // impact.STEP, slots)

    def test_complete_weekly_fallback_and_missing_recent_history(self):
        args = fixture(1, 8)
        args[2]["readings"].pop(37)
        readiness = impact.calculate(*args)["rooms"][0]["readiness"]
        self.assertEqual((readiness["continuous"], readiness["weekly"]), (37, 96))
        self.assertTrue(readiness["first_gap"])

    def test_unassessed_power_is_not_zero_waste(self):
        args = fixture(2, 1)
        for row in args[2]["readings"]:
            row.pop("occupants")
        report = impact.identify(impact.calculate(*args))
        self.assertIsNotNone(report["usage"])
        self.assertIsNone(report["waste"])
        self.assertEqual(report["waste_coverage"]["intervals"], 0)
        self.assertIn("Unavailable", impact_views.dashboard(report))
        rows = list(csv.DictReader(io.StringIO(impact_views.csv_bytes(report).decode("utf-8-sig"))))
        self.assertEqual(rows[1]["kwh"], "")
        self.assertEqual(answer(report, "compare waste R001 vs R002")["intent"], "unavailable")
        args[2]["readings"][0]["occupants"] = "1"
        partial = impact.calculate(*args)
        self.assertEqual(partial["waste"]["kwh"], 0)
        self.assertEqual(partial["waste_coverage"]["intervals"], 1)
        self.assertGreater(partial["waste_coverage"]["missing"], 0)

    def test_tomorrow_uses_generation_day_and_full_campus_day(self):
        report = sample()
        report["generated_at"] = "2026-12-12T20:00:00+00:00"  # Dec 13 in India
        peak = dict(kw=8, start_local="2026-12-14T09:00:00+05:30", covered_rooms=1,
                    total_rooms=1, contributors=[dict(room="R001")])
        report["forecast"] = dict(issued="2026-12-13T12:00:00+00:00", peak=peak)
        query = "When is tomorrow's peak?"
        self.assertEqual(answer(report, query)["intent"], "unavailable")
        self.assertEqual(answer(report, "show forecast peak")["intent"], "forecast")
        report["forecast"]["issued"] = "2026-12-13T18:30:00+00:00"
        self.assertEqual(answer(report, query)["intent"], "forecast")
        peak["start_local"] = "2026-12-07T09:00:00+05:30"
        self.assertEqual(answer(report, query)["intent"], "unavailable")

    def test_50_read_only_questions(self):
        r = sample()
        cases = []
        templates = {"consumption": ["show consumption", "show energy cost", "how much energy did we use"],
                     "peak": ["when was the peak", "show observed peak", "what was peak demand"],
                     "savings": ["show signed savings", "show follow-up", "how much did we save this period"],
                     "ranking": [f"which {k} had {prefix}most {w}waste" for k in ("lab", "room")
                                 for prefix in ("", "the ") for w in ("", "suspected ")],
                     "evidence": [f"why was R00{i} flagged" for i in (1, 2, 3)],
                     "compare": [f"compare {key} R001 vs R00{i}" for i in range(2, 7) for key in ("usage", "waste")],
                     "clarify": ["how much did we save", "waste", "peak", "compare", "which room", "what about last week",
                                 "savings", "why was unknown flagged", "compare usage R001 vs R001", "compare waste Q vs B"],
                     "unsupported": ["approve", "switch off R001", "email my report", "delete account", "reset", "open SQL",
                                     "show another campus", "change tariff", "run script", "show consumption and approve"]}
        before = json.dumps(r, sort_keys=True)
        for intent, questions in templates.items():
            for question in questions:
                cases.append(question)
                result = answer(r, question + "?")
                self.assertEqual(result["intent"], intent, question)
                self.assertEqual(result["snapshot"], r["snapshot"])
                facts = result["facts"]
                if intent == "compare":
                    self.assertEqual(facts["first"], r["rooms"][0][question.split()[1]])
                    self.assertEqual(facts["second"], next(x for x in r["rooms"] if x["room"] == question.split()[-1])[question.split()[1]])
                elif intent == "ranking":
                    self.assertEqual(facts["inr"], r["rooms"][0]["waste"]["inr"])
                elif intent == "savings":
                    self.assertEqual(facts, r["follow_up"])
                elif intent == "consumption":
                    self.assertEqual(facts, r["usage"])
                elif intent == "peak":
                    self.assertEqual(facts, r["peak"])
                elif intent == "evidence":
                    self.assertEqual(facts["counted"], next(x["counted"] for x in r["rooms"] if x["room"] == question.split()[2]))
        self.assertEqual(len(set(cases)), 50)
        self.assertEqual(json.dumps(r, sort_keys=True), before)


class ReportRoutes(Base):
    def test_two_analysts_late_reading_and_frozen_exports(self):
        with patch.object(live, "now", return_value=END):
            self.assertEqual(self.api.get("/api/impact").status_code, 401)
            login = self.api.post("/api/auth/register", json=setup(10, 2)).raise_for_status().json()
            self.api.headers["X-CSRF-Token"] = login["csrf"]
            path = "/api/impact?format=json"
            first = self.api.get(path).raise_for_status().json()
            snapshot = first["snapshot"]
            self.assertEqual(self.api.get(path).json()["snapshot"], snapshot)
            self.assertEqual(self.api.get("/api/impact/calendar").status_code, 403)
            self.assertEqual(self.api.get("/api/impact/weather-trial?room=missing").status_code, 404)
            weather = self.api.get("/api/impact/weather-trial?room=R001").raise_for_status().json()
            self.assertIsNone(weather["candidate"])
            self.assertEqual(len(weather["baseline"]), 96)
            forecast = self.api.get(path + "&forecast=true").raise_for_status().json()
            self.assertEqual(forecast["forecast"]["peak"]["covered_rooms"], 9)
            live.manual("LOAD@EXAMPLE.ORG", "R001", 0, 100)
            changed = self.api.get(path).raise_for_status().json()
            self.assertNotEqual(changed["usage"], first["usage"])
            self.assertNotEqual(changed["snapshot"], snapshot)
            export = "/api/impact?snapshot=" + snapshot
            self.assertEqual(self.api.get(export + "&format=json").json(), first)
            self.assertEqual(self.api.get(export + "&format=csv").content, impact_views.csv_bytes(first))
            self.assertIn(snapshot, self.api.get(export).text)
            self.assertNotIn("load@example", self.api.get(export).text.lower())
            self.assertEqual(self.api.get(export + "&end=2026-01-01").status_code, 422)
            self.assertEqual(self.api.get(export).headers["cache-control"], "no-store")
            with patch("backend.app.companion.time") as clock:
                clock.time.return_value = 10**11  # persistent expiry uses wall time across processes
                self.assertEqual(self.api.get(export).status_code, 409)
            snapshot = self.api.get(path).json()["snapshot"]
            export = "/api/impact?snapshot=" + snapshot
            body = dict(snapshot=snapshot, question="show consumption")
            self.assertEqual(self.api.post("/api/impact/ask", json=body).json()["facts"], changed["usage"])
            with TestClient(app) as other:
                signup = other.post("/api/auth/register", json=wizard_body()).raise_for_status().json()
                self.assertEqual(other.get(export).status_code, 409)
                self.assertEqual(other.post("/api/impact/ask", json=body).status_code, 403)
                other.headers["X-CSRF-Token"] = signup["csrf"]
                self.assertEqual(other.post("/api/impact/ask", json=body).status_code, 409)
                self.assertIsNone(other.get(path).json()["usage"])

    def test_pdf_failure_and_no_external_request(self):
        with patch.object(live, "fetch_weather", side_effect=AssertionError("offline")):
            self.api.post("/api/auth/register", json=wizard_body()).raise_for_status()
            with patch.object(impact_views, "pdf_bytes", side_effect=RuntimeError):
                self.assertEqual(self.api.get("/api/impact?format=pdf").status_code, 503)
            self.assertEqual(self.api.get("/api/impact?format=csv").status_code, 200)
