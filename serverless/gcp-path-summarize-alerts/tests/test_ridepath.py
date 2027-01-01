import json
from datetime import date, datetime
from pathlib import Path
from unittest import TestCase

from scripts.run_gepa import TARGET_CONFIGS, ridepath_examples
from scripts.run_simple_gepa import TARGET_CONFIGS as TEXT_TARGETS
from src.models import PathStation


class RidePathCasesTest(TestCase):
    def test_2026_sources_and_holdout(self):
        fixtures = Path(__file__).parent / "fixtures"
        live = json.loads((fixtures / "ridepath_2026.json").read_text())
        cached = [
            row
            for file in fixtures.glob("ridepath_2026_*.json")
            for row in json.loads(file.read_text())
        ]
        self.assertTrue(live and cached)
        for row in live:
            self.assertTrue(row["posted_at"])
            for stamp in row["posted_at"]:
                posted = datetime.fromisoformat(stamp)
                self.assertIsNotNone(posted.tzinfo)
                self.assertEqual(posted.year, 2026)
        for row in cached:
            self.assertEqual(date.fromisoformat(row["cached_on"]).year, 2026)
        alerts = {row["alert"] for row in live + cached}
        self.assertEqual(len(alerts), len(live) + len(cached))
        cases = [row["case"] for row in live + cached]
        self.assertEqual(len(set(cases)), len(cases))
        self.assertTrue(all(case.strip() for case in cases))
        for target, config in TARGET_CONFIGS.items():
            existing = {
                ex.alert for ex in config.trainset_builder() + config.valset_builder()
            }
            self.assertTrue(alerts.isdisjoint(existing))
            expected = {
                text
                for text in alerts
                if ("elevator" in text.lower()) == (target == "elevator_area")
            }
            examples = ridepath_examples(target)
            self.assertCountEqual([ex.alert for ex in examples], expected)
            for example in examples:
                self.assertEqual(example.inputs().toDict(), {"alert": example.alert})

    def test_prompt_examples_have_distinct_inputs(self):
        seen = set()
        for name, config in (TARGET_CONFIGS | TEXT_TARGETS).items():
            for build in (config.trainset_builder, config.valset_builder):
                examples = build()
                self.assertTrue(examples, name)
                for example in examples:
                    key = tuple(sorted(example.inputs().items()))
                    self.assertNotIn(key, seen)
                    seen.add(key)

    def test_alternatives_are_not_elevator_outages(self):
        cases = ridepath_examples("elevator_area")
        cross_honoring = next(
            ex for ex in cases if "Due to electrical issues" in ex.alert
        )
        self.assertEqual(
            cross_honoring.affected_stations.affected_stations, [PathStation.EXP]
        )
        escalator = next(ex for ex in cases if ex.alert.startswith("Escalators"))
        self.assertEqual(escalator.affected_stations.affected_stations, [])
