"""Cross-campus reporting stays offline. Question results stay within one snapshot."""
import json
import unittest

from backend.app import impact
from backend.app.impact_questions import answer
from scripts.campus_portfolio import portfolio
from scripts.impact_sample import fixture


def campus(name, size=2, days=3, **changes):
    args = fixture(size, days)
    args[0]["campus"] = name
    report = impact.calculate(*args)
    return impact.identify({**report, **changes})


class Portfolio(unittest.TestCase):
    def test_totals_weighted_coverage_and_distinct_peaks(self):
        first, second = campus("East", 2), campus("West", 10)
        report = portfolio([first, second])
        self.assertEqual(report["coverage"]["expected"], 12 * 3 * 96)
        self.assertEqual(report["coverage"]["missing"], 6)
        self.assertEqual(report["coverage"]["percent"], 99.83)
        self.assertEqual([x["observed_peak_kw"] for x in report["campuses"]],
                         [x["peak"]["kw"] for x in [first, second]])
        self.assertNotIn("peak", report)
        self.assertAlmostEqual(report["usage"]["kwh"], first["usage"]["kwh"] + second["usage"]["kwh"])
        self.assertNotIn("R001", json.dumps(report))

    def test_missing_values_propagate_by_unit(self):
        r = campus("East", usage=dict(kwh=10, inr=None, kg=4))
        combined = portfolio([r, campus("West")])
        self.assertIsNone(combined["usage"]["inr"])
        self.assertGreater(combined["usage"]["kg"], 4)

    def test_rejects_mixed_duplicate_partial_and_altered_inputs(self):
        first = campus("East")
        altered = campus("West")
        altered["start"] = "2020-11-10"
        for other in [campus("  EAST  "), campus("West", origin="Synthetic example"), campus("South", days=2),
                      campus("West", partial=True), campus("West", timezone="UTC"), altered]:
            with self.subTest(name=other["campus"]), self.assertRaises(ValueError):
                portfolio([first, other])


class Questions(unittest.TestCase):
    def test_500_room_questions_are_grounded(self):
        report = campus("South", 100, 2)
        initial = json.dumps(report, sort_keys=True)
        cases = set()
        for room in report["rooms"]:
            for key in ("cost", "usage", "emissions", "coverage", "waste"):
                prompt = f'Show {key} for {room["room"]}?'
                cases.add(prompt)
                result = answer(report, prompt)
                self.assertEqual(result["intent"], "room_" + key)
                self.assertEqual(result["snapshot"], report["snapshot"])
                facts = result["facts"]
                self.assertEqual(facts["room"], room["room"])
                if key == "coverage":
                    self.assertEqual(facts, dict(room=room["room"], **room["coverage"]))
                else:
                    values = room["waste" if key == "waste" else "usage"]
                    unit = {"cost": "inr", "emissions": "kg"}.get(key, "kwh")
                    self.assertEqual((facts["value"], facts["unit"]), (values[unit], unit))
        self.assertEqual(len(cases), 500)
        self.assertEqual(json.dumps(report, sort_keys=True), initial)

    def test_missing_rates_and_unsupported_instructions(self):
        r = campus("North")
        for prompt, key in [("Show emissions", "usage"), ("Show signed cost change", "follow_up"),
                            ("Show suspected waste", "waste")]:
            self.assertEqual(answer(r, prompt)["facts"], r[key])
        self.assertEqual(answer(r, "How many readings are missing?")["facts"]["meter"], r["coverage"])
        r["usage"]["kg"] = None
        r["follow_up"]["net"]["inr"] = None
        r["rooms"][0]["usage"]["inr"] = None
        for prompt in ("Show emissions", "Show signed cost change", "Show cost for " + r["rooms"][0]["room"]):
            self.assertEqual(answer(r, prompt)["intent"], "unavailable")
        self.assertEqual(answer(r, "Show coverage for unknown")["intent"], "clarify")
        self.assertEqual(answer(r, "Show coverage for R001 and change cost")["intent"], "unsupported")
