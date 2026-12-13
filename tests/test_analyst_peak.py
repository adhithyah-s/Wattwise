"""Check simultaneous campus demand, coverage and constrained what-if scenarios."""
import unittest
from datetime import timedelta
from unittest.mock import patch

from backend.app import account_model, demand, live
from tests.test_guided_setup import IST, at, wizard_body
from tests.test_improvements import Base


class PeakDemand(unittest.TestCase):
    issue = at(23, 45)
    rooms = {"a": {"name": "A"}, "b": {"name": "B"}}

    def fit(self, *values):
        points = [{"time": (self.issue + i * account_model.STEP).isoformat(),
                   "model": kw, "baseline": None}
                  for i, kw in enumerate([*values, *([0.] * (96 - len(values)))], 1)]
        return {"points": points, "mae_model": 1, "mae_baseline": None, "test_rows": 39}

    def run_summary(self, modelled, limits=None, weekly=()):
        return demand.summarize(self.rooms, self.issue, modelled, weekly, 8, IST, limits or {})

    def cap(self, kw, idle=0., offset=0):
        return {"a": {"start": self.issue + offset * account_model.STEP,
                      "until": self.issue + account_model.STEP * (offset + 1),
                      "switchable_kw": kw, "idle_kw": idle}}

    def test_peak_moves_and_only_simultaneous_load_is_counted(self):
        rooms, series, peak = self.run_summary({"a": self.fit(8, 3), "b": self.fit(2, 6)}, self.cap(2))
        self.assertEqual(sum(r["peak_kw"] for r in rooms), 14)
        self.assertEqual([s["model"] for s in series[:2]], [10, 9])
        self.assertEqual((peak["kw"], peak["scope"]), (10, "campus"))
        self.assertEqual([p["kw"] for p in peak["contributors"]], [8, 2])
        self.assertEqual(peak["start_local"], "2026-12-14T23:45:00+05:30")
        self.assertEqual(peak["end_local"], "2026-12-15T00:00:00+05:30")
        after = peak["scenario"]
        self.assertEqual((after["kw"], after["peak_reduction_kw"], after["energy_reduction_kwh"]), (9, 1, .5))
        self.assertEqual(after["end_local"], "2026-12-15T00:15:00+05:30")

    def test_partial_coverage_ties_and_missing_rooms(self):
        model = self.fit(2, 2, 1)
        model["points"].reverse()
        rooms, series, peak = self.run_summary({"a": model})
        self.assertEqual(peak["scope"], "covered_rooms")
        self.assertEqual(peak["excluded_rooms"], ["b"])
        self.assertEqual(peak["tied_intervals"], 2)
        self.assertEqual(peak["interval_end_utc"], series[0]["time"])
        self.assertEqual(rooms[0]["peak_time"], series[0]["time"])
        self.assertIsNone(rooms[1]["peak_kw"])
        self.assertIsNone(peak["scenario"])
        self.assertIsNone(self.run_summary({})[2])

    def test_invalid_curve_cannot_inflate_peak_or_hide_valid_weekly_fallback(self):
        for problem in ("duplicate", "out_of_window", "nan", "negative"):
            curve = self.fit(12)
            points = curve["points"]
            if problem == "duplicate":
                points[0] = points[-1]
            elif problem == "out_of_window":
                points[0]["time"] = self.issue.isoformat()
            else:
                points[0]["model"] = float("nan") if problem == "nan" else -1
            self.assertIsNone(self.run_summary({"a": curve})[2])
            weekly = [{"room": "a", "interval_end": p["time"], "baseline_kw": "3"} for p in self.fit()["points"]]
            _, _, peak = self.run_summary({"a": curve, "b": self.fit(1)}, weekly=weekly)
            self.assertEqual(peak["kw"], 4)
            self.assertEqual(peak["contributors"][0]["method"], "Weekly baseline")

    def test_off_peak_cut_does_not_reduce_peak_and_preserves_idle_floor(self):
        _, _, peak = self.run_summary({"a": self.fit(10, 4)}, self.cap(100, idle=3., offset=1))
        self.assertEqual(peak["scenario"]["peak_reduction_kw"], 0)
        self.assertEqual(peak["scenario"]["energy_reduction_kwh"], .25)


class PeakWorkspace(Base):
    def setUp(self):
        super().setUp()
        self.clock = self.enterContext(patch.object(live, "now", return_value=at(17)))
        body = wizard_body()
        week = at(17) - timedelta(days=7)
        readings = [f"lab-1,{(week+i*account_model.STEP).isoformat()},2.2" for i in range(1, 97)]
        body["datasets"]["readings"] = "room,interval_end,kw\n" + "\n".join(readings + [f"lab-1,{at(17).isoformat()},2.2"])
        body["datasets"]["timetable"] += "\nlab-1,Monday,17:40,18:30,,,,,"
        response = self.api.post("/api/auth/register", json=body)
        self.assertEqual(response.status_code, 200, response.text)
        self.api.headers["X-CSRF-Token"] = response.json()["csrf"]

    def read(self):
        return self.api.get("/api/account/workspace").json()

    def count(self, n):
        saved = self.api.post("/api/account/rooms/count", json={"room": "lab-1", "occupants": n})
        self.assertEqual(saved.status_code, 200, saved.text)

    def test_measured_empty_only_and_no_partial_intervals_or_class_overlap(self):
        self.assertIsNone(self.read()["forecast_peak"]["scenario"])  # timetable estimate only
        self.count(0)
        data = self.read()
        self.assertEqual(data["forecast_peak"]["covered_rooms"], 1)
        self.assertEqual(data["forecast_peak"]["tied_intervals"], 96)
        self.assertEqual(data["forecast_peak"]["scenario"]["energy_reduction_kwh"], 1.)
        self.clock.return_value = at(17, 5)
        self.assertEqual(self.read()["forecast_peak"]["scenario"]["energy_reduction_kwh"], .5)
        self.count(1)
        self.assertIsNone(self.read()["forecast_peak"]["scenario"])
        self.count(0)
        self.clock.return_value = at(17, 15)
        self.assertIsNone(self.read()["forecast_peak"]["scenario"])

    def test_dismissal_removes_scenario_without_mutating_forecast(self):
        self.count(0)
        before = self.read()
        flag = before["flags"][0]
        result = self.api.post("/api/account/actions", json={"room": "lab-1", "decision": "dismissed",
                               "reading_revision": flag["reading_revision"], "interval_end": flag["interval_end_utc"]})
        self.assertEqual(result.status_code, 200)
        after = self.read()
        self.assertIsNone(after["forecast_peak"]["scenario"])
        self.assertEqual(before["forecast_series"], after["forecast_series"])
        self.assertEqual(before["forecast_totals"], after["forecast_totals"])
