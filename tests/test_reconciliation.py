"""Recompute reported changes from meter rows independent of the application."""
from datetime import timedelta
import unittest

from backend.app import impact
from scripts.impact_sample import END, fixture, sample
from scripts.reconcile_follow_up import reconcile


class Reconciliation(unittest.TestCase):
    def setUp(self):
        self.args = fixture(2, 7)
        self.rows = self.args[2]["readings"]
        # The sample intentionally omits the first R002 follow-up. Fill it for the complete case.
        self.rows.append(dict(room="R002", kw="1.2", occupants="0",
                              interval_end=(END - timedelta(hours=3)).isoformat()))
        self.rates = [dict(effective=None, tariff=3, emissions=.8),
                      dict(effective=(END - timedelta(hours=2)).isoformat(), tariff=7.2, emissions=.727)]

    def report(self):
        return impact.identify(impact.calculate(*self.args, rate_history=self.rates))

    def test_signed_higher_and_lower_with_factor_change_and_out_of_order_readings(self):
        r = self.report()
        self.assertGreater(r["decisions"][0]["net"]["kwh"], 0)
        self.assertLess(r["decisions"][1]["net"]["kwh"], 0)
        out = reconcile(r, reversed(self.rows))
        self.assertEqual(out["status"], "matched")
        self.assertEqual(out["reference"], r["follow_up"])

    def test_missing_and_ambiguous_input(self):
        report = self.report()
        self.assertEqual(reconcile(report, self.rows[1:])["status"], "mismatch")
        del self.rows[0]
        self.assertEqual(reconcile(self.report(), self.rows)["status"], "incomplete")
        with self.assertRaisesRegex(ValueError, "duplicate"):
            reconcile(report, self.rows + self.rows[:1])
        when = self.args[3][0]["interval_end"]
        with self.assertRaisesRegex(ValueError, "lacks"):
            reconcile(report, [r for r in self.rows if r["interval_end"] != when])

    def test_no_evidence_or_missing_factor_never_pass(self):
        self.rates[0]["tariff"] = None
        self.assertEqual(reconcile(self.report(), self.rows)["status"], "incomplete")
        self.args[3].clear()
        self.assertEqual(reconcile(self.report(), self.rows)["status"], "no_evidence")

    def test_missing_or_changed_baseline(self):
        report = self.report()
        self.args[3][0]["kw_before"] = 9
        outcome = reconcile(self.report(), self.rows)
        self.assertEqual(outcome["differences"], dict(baseline=1, decision=1, total=1))
        report["follow_up"]["net"]["kwh"] = 99
        with self.assertRaisesRegex(ValueError, "identifier"):
            reconcile(report, self.rows)

    def test_simulation_rejected_and_partial_first_slot_excluded(self):
        self.args[3][0]["decided"] = (END - timedelta(minutes=179)).isoformat()
        r = self.report()
        self.assertEqual(reconcile(r, self.rows)["reference"]["intervals"], 24)
        r["origin"] = "Simulation"
        del r["snapshot"]
        with self.assertRaisesRegex(ValueError, "analyst"):
            reconcile(impact.identify(r), self.rows)
        self.assertEqual(reconcile(sample(), fixture()[2]["readings"])["status"], "incomplete")
