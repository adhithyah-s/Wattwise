"""Offline regression tests for the UNICON evaluation. No meter download needed."""
import csv
import io
import json
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch
from zoneinfo import ZoneInfo

import numpy as np

from scripts import evaluate_unicon as bench


class EvaluationTests(unittest.TestCase):
    cutoff = datetime(2019, 1, 31, 14, tzinfo=bench.UTC)

    def setUp(self):
        self.values = {self.cutoff + i * bench.STEP: float(20 + (i % 96) * .25)
                       for i in range(1 - bench.HISTORY, 97)}
        self.targets = bench.target_times(self.cutoff)
        self.addCleanup(bench.model.forget, "unicon-offline")

    def result(self):
        return bench.day_result(self.values, bench.FIXED, self.cutoff.astimezone(bench.FIXED).date(), True)

    def test_input_pin_fails_closed_even_if_download_requested(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "sample.csv"
            with self.assertRaisesRegex(ValueError, "Missing sample"):
                bench.source_bytes(path, False)
            path.write_bytes(b"other")
            with self.assertRaisesRegex(ValueError, "checksum mismatch"):
                bench.source_bytes(path, True)
            self.assertEqual(path.read_bytes(), b"other")

    def test_cleaning_excludes_all_duplicate_rows_and_invalid_measurements(self):
        data = b"""meter_id,timestamp,demand_kW
5,2019-01-01 00:00,1
5,2019-01-01 00:00,2
5,2019-01-01 00:00,3
5,2019-01-01 00:15,nan
5,2019-01-01 00:30,-1
5,2019-01-01 00:45,0
5,2019-01-01 00:46,1
6,2019-01-01 00:45,4
5,invalid,1
"""
        values, counts = bench.parse_sample(data, bench.FIXED)
        self.assertEqual(list(values.values()), [0.])
        self.assertEqual(counts, {"rows": 9, "accepted": 1, "invalid_demand": 2, "invalid_timestamp": 1,
                                  "duplicate_rows": 3, "other_meter": 1, "malformed": 1})

    def test_dst_policy_rejects_ambiguous_and_nonexistent_stamps(self):
        zone = ZoneInfo("Australia/Melbourne")
        for month, day, reason in [(4, 7, "ambiguous_time"), (10, 6, "nonexistent_time")]:
            stamp = datetime(2019, month, day, 2, 15)
            self.assertEqual(bench.clock_to_utc(stamp, zone), (None, reason))
            self.assertEqual(bench.day_result({}, zone, stamp.date(), False)["current_status"], "clock_change_day")
            self.assertIsNone(bench.clock_to_utc(stamp, bench.FIXED)[1])

    def test_history_window_includes_issue_and_no_future_values(self):
        history = bench.select_window(self.values, self.cutoff)
        self.assertEqual((len(history), max(history), min(history)),
                         (2688, self.cutoff, self.cutoff - 28 * bench.DAY + bench.STEP))
        self.assertEqual((len(self.targets), self.targets[0], self.targets[-1]),
                         (96, self.cutoff + bench.STEP, self.cutoff + bench.DAY))

    def test_future_values_change_errors_but_not_model_predictions(self):
        seen = []
        original = bench.current_forecast

        def capture(history, targets, zone):
            self.assertLessEqual(max(history), self.cutoff)
            seen.append(original(history, targets, zone))
            return seen[-1]

        with patch.object(bench, "current_forecast", side_effect=capture):
            before = self.result()
            bench.model.forget("unicon-offline")
            self.values[self.targets[0]] = 5000
            after = self.result()
        self.assertEqual(seen[0], seen[1])
        self.assertEqual(before["max_prediction_change_kw"], 0)
        self.assertEqual(after["max_prediction_change_kw"], 0)
        self.assertGreater(after["current_mae_kw"], before["current_mae_kw"])

    def test_gap_in_second_day_excludes_only_the_new_model(self):
        del self.values[self.cutoff - 105 * bench.STEP]
        row = self.result()
        self.assertEqual((row["audit_status"], row["current_status"]), ("scored", "gap_in_latest_192"))
        self.assertEqual(bench.summarize([row], "current")["targets"], 0)
        self.assertEqual(bench.summarize([row], "audit")["targets"], 96)

    def test_incomplete_comparisons_do_not_train(self):
        for delta, reason in [(0, "missing_issue"), (1, "incomplete_target"),
                              (-1, "incomplete_daily"), (-660, "incomplete_weekly")]:
            stamp = self.cutoff + bench.STEP * delta
            value = self.values.pop(stamp)
            with patch.object(bench, "audit_forecast", side_effect=AssertionError):
                self.assertEqual(self.result()["audit_status"], reason)
            self.values[stamp] = value
        for i in range(1500, 1800):
            self.values.pop(self.cutoff - i * bench.STEP)
        self.assertEqual(self.result()["current_status"], "history_below_90pct")

    def test_signed_energy_and_peak_errors_and_pooled_rmse(self):
        actual = [0.] * 94 + [1., 3.]
        forecast = [0.] * 94 + [2., 2.]
        metrics = bench.score(actual, forecast)
        self.assertEqual(metrics["energy_ae_kwh"], 0)
        self.assertEqual(metrics["peak_ae_kw"], 1)
        self.assertEqual(metrics["peak_time_ae_min"], 15)
        self.assertEqual(metrics["peak_within_15min"], 1)
        late = bench.score(actual, [4.] + [0.] * 95)
        self.assertEqual(late["peak_time_ae_min"], 1425)
        self.assertEqual(late["peak_within_15min"], 0)
        self.assertEqual(metrics["mae_kw"], 2 / 96)
        with self.assertRaises(ValueError):
            bench.score(actual, [1])
        rows = []
        for kw in (3., 4.):
            scores = bench.score([0.] * 96, [kw] * 96)
            row = {f"{m}_{key}": val for m in ("current", "daily", "weekly") for key, val in scores.items()}
            rows.append({**row, "current_status": "scored"})
        self.assertAlmostEqual(bench.summarize(rows, "current")["current"]["rmse_kw"], np.sqrt(12.5))

    def test_day_bootstrap_is_paired_reproducible_and_handles_zero(self):
        result = bench.paired_mae([3., 1., 5.], [5., 3., 7.])
        self.assertEqual(result["paired_day_ci95_kw"], [2., 2.])
        self.assertEqual(result["days_won"], 3)
        self.assertIsNone(bench.paired_mae([1.], [0.])["mae_reduction_pct"])
        self.assertEqual(bench.paired_mae([1., 3.], [2., 1.]), bench.paired_mae([1., 3.], [2., 1.]))

    def test_saved_evidence_reconciles_with_all_daily_rows(self):
        folder = bench.OUTPUT
        rows = list(csv.DictReader(io.StringIO((folder / "daily.csv").read_text(encoding="utf-8"))))
        self.assertEqual(len(rows), 2 * bench.DAYS)
        results = json.loads((folder / "summary.json").read_text(encoding="utf-8"))
        manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["dataset"]["sha256"], bench.SHA256)
        for key, model, zone in [("audit_fixed", "audit", str(bench.FIXED)),
                                 ("current_fixed", "current", str(bench.FIXED)),
                                 ("current_melbourne", "current", "Australia/Melbourne")]:
            sample = [r for r in rows if r["zone"] == zone and r[model + "_status"] == "scored"]
            self.assertEqual(len(sample) * 96, results[key]["targets"])
            self.assertEqual(len(set(r["day"] for r in sample)), len(sample))
            self.assertAlmostEqual(sum(float(r[model + "_mae_kw"]) for r in sample) / len(sample),
                                   results[key][model]["mae_kw"])
        self.assertEqual(results["audit_fixed"]["targets"], 20640)
        self.assertEqual(round(results["audit_fixed"]["vs_weekly"]["mae_reduction_pct"], 1), 19.2)
