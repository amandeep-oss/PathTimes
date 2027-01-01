from unittest import TestCase

from evaluation.report import totals
from evaluation.run import dataset, previous_prompt


class ComparisonTests(TestCase):
    def test_fresh_inputs_are_outside_the_search_and_original_six(self):
        rows = dataset()
        new = {r["alert"] for r in rows if r["split"] == "test"}
        earlier = {r["alert"] for r in rows if r["split"] != "test"}
        self.assertTrue(new.isdisjoint(earlier))
        self.assertEqual(len(new), 12)
        self.assertEqual(len(earlier), 18)
        self.assertEqual(
            next(
                r["split"] for r in rows if r["case"] == "replacement-trains-and-buses"
            ),
            "regression",
        )
        self.assertNotEqual(previous_prompt("fast"), previous_prompt("slow"))
        for row in rows:
            self.assertTrue(row["ideal"].strip())
            self.assertTrue(row["facts"])
            self.assertTrue(all(f.strip() for f in row["facts"]))

    def test_strict_pass_is_separate_from_coverage(self):
        base = dict(
            accurate=True,
            exact=True,
            recall=1,
            concise=True,
            readable=True,
            passed=True,
            cost=0.001,
            seconds=1,
        )
        result = totals(
            [base, dict(base, exact=False, passed=False, cost=0.003, seconds=3)]
        )
        self.assertEqual(result["n"], 2)
        self.assertEqual(result["passed"], 1)
        self.assertEqual(result["coverage"], 1)
        self.assertEqual(result["mean_usd"], 0.002)
        self.assertEqual(result["median_s"], 2)
