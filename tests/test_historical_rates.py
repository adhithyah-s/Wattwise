"""Interval accounting independent of current prices and rate revisions."""
import csv
from datetime import timedelta
import io
import unittest
from unittest.mock import patch

from pydantic import ValidationError
from backend.app import impact, impact_questions, impact_views, live, rates, storage
from scripts.impact_sample import fixture, END, STEP
from scripts.benchmark_impact import setup
from tests.test_improvements import Base


def history(start=END-STEP, old=2, new=10):
    return [dict(effective=None, tariff=old, emissions=.5),
            dict(effective=start.isoformat(), tariff=new, emissions=.75)]


class Pricing(unittest.TestCase):
    def test_mixed_rate_rebound_midnight_and_rounding(self):
        args = fixture(1, 1)
        rows = args[2]["readings"] = args[2]["readings"][:2]
        rows[0]["kw"], rows[1]["kw"] = "4.2", "0.2"
        args[3][0]["decided"] = (END - 2 * STEP).isoformat()
        r = impact.identify(impact.calculate(*args, rate_history=history()))
        self.assertEqual(r["usage"], dict(kwh=1.1, inr=10.6, kg=.81))
        self.assertEqual(r["follow_up"]["net"], dict(kwh=0, inr=-4, kg=-.13))
        self.assertEqual(r["decisions"][0]["net"], r["follow_up"]["net"])
        self.assertEqual(r["waste"], dict(kwh=1, inr=10, kg=.75))
        self.assertIsNone(r["factors"]["inr_per_kwh"])
        self.assertTrue(r["rate_periods"][0]["end"].endswith("23:45:00+05:30"))
        rows = list(csv.DictReader(io.StringIO(impact_views.csv_bytes(r).decode("utf-8-sig"))))
        self.assertEqual([float(row["inr_per_kwh"]) for row in rows if row["section"] == "rate_period"], [2, 10])
        self.assertEqual(float(rows[3]["inr"]), -4)
        self.assertIn("2 rate periods", impact_views.dashboard(r))
        self.assertEqual(impact.calculate(*args, rate_history=history(END))["usage"]["inr"], 2.2)

    def test_cost_rank_and_energy_rank_are_distinct(self):
        args = fixture(2, 1)
        args[2]["readings"] = [dict(room="R001", kw=4.2, occupants=0, interval_end=(END - STEP).isoformat()),
                               dict(room="R002", kw=2.2, occupants=0, interval_end=END.isoformat())]
        args[2]["readings"].reverse()
        r = impact.identify(impact.calculate(*args, rate_history=history()))
        self.assertEqual(r["rooms"][0]["room"], "R002")
        self.assertEqual(impact_questions.answer(r, "Which room had the most waste?")["facts"]["rooms"], ["R001"])

    def test_unknown_tariff_is_independent_of_energy_and_emissions(self):
        args = fixture(1, 1)
        r = impact.identify(impact.calculate(*args, rate_history=history(old=None)))
        self.assertIsNone(r["usage"]["inr"])
        self.assertIsNotNone(r["usage"]["kg"])
        self.assertEqual(r["ranking_unit"], "kwh")
        self.assertEqual(impact_questions.answer(r, "Show energy cost")["intent"], "unavailable")
        self.assertIn("Unavailable", impact_views.dashboard(r))
        self.assertEqual(impact.calculate(*args, rate_history=history(old=0, new=0))["usage"]["inr"], 0)

    def test_invalid_boundaries(self):
        for entries in [[], history()[1:], history() * 2, history(END + timedelta(minutes=3)),
                        history(old=-1), history(new=float("inf")), history(END.replace(tzinfo=None)),
                        history() + history(END - 2*STEP)[1:]]:
            with self.subTest(entries=entries), self.assertRaises(ValidationError):
                rates.Schedule(revision=1, periods=entries)

    def test_multiple_edits_in_same_unfinished_interval(self):
        with storage.transaction(True) as db:
            db.executescript(storage.SCHEMA)
            a, b, c = [dict(tariff=v, emissions=.3) for v in (5, 7, 12)]
            rates.on_edit(db, "owner", 2, a, b, END + timedelta(minutes=1))
            rates.on_edit(db, "owner", 3, b, c, END + timedelta(minutes=9))
            ledger = rates.Ledger(c, rates.read(db, "owner"))
            self.assertEqual(ledger.at(END)[0], 5)
            self.assertEqual(ledger.at(END + STEP)[0], 12)
            self.assertEqual(len(ledger.periods), 2)


class RateRoutes(Base):
    def test_backfill_revision_and_snapshot(self):
        with patch.object(live, "now", return_value=END):
            body = setup(2, 2)
            login = self.api.post("/api/auth/register", json=body).raise_for_status().json()
            url = "/api/impact/rates"
            path = "/api/impact?format=json&end=" + str(END.date())
            original = self.api.get(path).raise_for_status().json()
            before = self.api.get(url).raise_for_status().json()
            entries = history()
            entries[-1].update(tariff=body["tariff"], emissions=body["emissions"])
            proposal = dict(revision=before["revision"], periods=entries)
            self.assertEqual(self.api.put(url, json=proposal).status_code, 403)
            self.api.headers["X-CSRF-Token"] = login["csrf"]
            self.assertEqual(self.api.put(url, json=dict(proposal, periods=history())).status_code, 422)
            self.api.put(url, json=proposal).raise_for_status()
            self.assertEqual(self.api.put(url, json=proposal).status_code, 409)
            revised = self.api.get(path).raise_for_status().json()
            self.assertNotEqual(revised["usage"]["inr"], original["usage"]["inr"])
            self.assertEqual(revised["usage"]["kwh"], original["usage"]["kwh"])
            old = self.api.get("/api/impact?format=json&snapshot=" + original["snapshot"]).json()
            self.assertEqual(old, original)
            self.assertEqual(self.api.get(url).json()["periods"], entries)
            body["tariff"] = 23
            self.api.post("/api/account/workspace?revision=2", json=body).raise_for_status()
            self.assertEqual(self.api.get(path).json()["usage"], revised["usage"])
            self.assertEqual(self.api.get(url).json()["periods"][-1]["tariff"], 23)
