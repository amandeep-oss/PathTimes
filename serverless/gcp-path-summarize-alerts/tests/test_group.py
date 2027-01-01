from unittest import TestCase
from unittest.mock import patch

from evaluation.run import grouped_dataset
from src.llm.group import Group, Update, decode
from src.llm.providers import Notice, Usage
from src.llm import LlmSummarizer, LlmType


class GroupTests(TestCase):
    def test_separate_incidents(self):
        rows = grouped_dataset()
        self.assertEqual(len({r["case"] for r in rows}), 19)
        seen = set()
        for row in rows:
            group = decode(row["alert"])
            self.assertTrue(group.history)
            self.assertNotIn(group.latest.text, {u.text for u in group.history})
            for update in row["updates"]:
                key = (update["time"], update["text"])
                self.assertNotIn(key, seen)
                seen.add(key)

    def test_only_ground_current_service_and_search_current_events(self):
        old = Update(
            time=1,
            text="HOB-33 suspended. Shuttle buses between Hoboken and Newport. Event at Red Bull Arena.",
        )
        group = Group(
            latest=Update(time=2, text="NWK-WTC resuming normal service."),
            history=[old],
        )
        notice = Notice(
            summary="Normal service is resuming.",
            affected_lines=["NWK_WTC"],
            affected_stations=[],
        )
        usage = Usage(model="test", input_tokens=500, output_tokens=40)
        for tier in LlmType:
            with (
                patch(
                    "src.llm.summarizer.generate", return_value=(notice, usage)
                ) as generate,
                patch("src.llm.summarizer.enrich_stadium") as lookup,
            ):
                result = LlmSummarizer(tier).summarize(group.encode())
                generate.assert_called_once()
                self.assertIn("latest is authoritative", generate.call_args.args[1])
                self.assertEqual(generate.call_args.args[2], group.model_dump_json())
                self.assertEqual(result.affected_stations.affected_stations, [])
                self.assertEqual(result.affected_area_cost, 0)
                lookup.assert_not_called()
