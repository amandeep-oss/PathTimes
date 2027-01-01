from pathlib import Path
from unittest import TestCase

import dspy

from src.llm.responses.signatures import (
    AffectedAreasSignature,
    ElevatorAffectedAreasSignature,
    PreprocessSignature,
    RemoveSingleAreaSignature,
    SummarySignature,
)


class PromptTests(TestCase):
    def test_all_five_prompts_reach_the_system_message(self):
        prompts = Path(__file__).resolve().parents[1] / "src/llm/responses/prompts"
        alert = {"alert": "unique alert input"}
        for signature, name, inputs in (
            (AffectedAreasSignature, "areas", alert),
            (ElevatorAffectedAreasSignature, "elevator_areas", alert),
            (PreprocessSignature, "preprocess", alert),
            (SummarySignature, "summary", alert),
            (
                RemoveSingleAreaSignature,
                "remove_single_area",
                {"text": "unique summary input", "single_area": "NWK_WTC"},
            ),
        ):
            with self.subTest(name=name):
                expected = (prompts / f"{name}_prompt.txt").read_text().strip()
                self.assertTrue(expected)
                self.assertEqual(signature.instructions.strip(), expected)
                self.assertNotRegex(expected, r"\{\w+\}|\[\[ ##")
                system, user = dspy.ChatAdapter().format(
                    signature, demos=[], inputs=inputs
                )
                self.assertEqual(system["role"], "system")
                self.assertIn(
                    " ".join(expected.split()), " ".join(system["content"].split())
                )
                for value in inputs.values():
                    self.assertEqual(user["content"].count(value), 1)
