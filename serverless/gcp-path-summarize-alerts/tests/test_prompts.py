import json
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

import dspy
import httpx
from google.oauth2.credentials import Credentials

from src.llm.dspy_utils import lm_for_type, LlmType
from src.llm.responses.affected_areas_response import AffectedAreasModule
from src.llm.responses.elevator_affected_areas_response import (
    ElevatorAffectedAreasModule,
)
from src.llm.responses.preprocess_response import PreprocessModule
from src.llm.responses.remove_single_area_response import RemoveSingleAreaModule
from src.llm.responses.summary_response import SummaryModule


class PromptTests(TestCase):
    def test_all_five_prompts_reach_the_system_message(self):
        prompts = Path(__file__).resolve().parents[1] / "src/llm/responses/prompts"
        alert = {"alert": "unique alert input"}
        for module, name, inputs in (
            (AffectedAreasModule(LlmType.FAST), "areas", alert),
            (ElevatorAffectedAreasModule(), "elevator_areas", alert),
            (PreprocessModule(), "preprocess", alert),
            (SummaryModule(LlmType.SLOW), "summary", alert),
            (
                RemoveSingleAreaModule(),
                "remove_single_area",
                {"text": "unique summary input", "single_area": "NWK_WTC"},
            ),
        ):
            with self.subTest(name=name):
                signature = module._predict.signature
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

    def test_provider_request_settings(self):
        # Stop at the HTTP boundary, before any retry or provider call.
        class Captured(BaseException):
            pass

        messages = [
            {"role": "system", "content": "instructions"},
            {"role": "user", "content": "notice"},
        ]

        def capture(client, request, **kwargs):
            requests.append(request)
            raise Captured()

        requests = []
        with (
            patch.object(httpx.Client, "send", capture),
            patch.object(Credentials, "refresh"),
            patch(
                "google.auth.default", return_value=(Credentials("fake"), "local-test")
            ),
        ):
            for speed in (LlmType.FAST, LlmType.SLOW):
                lm = lm_for_type(speed)
                if speed is LlmType.SLOW:
                    lm.kwargs["api_key"] = "fake"
                with self.assertRaises(Captured):
                    lm(messages=messages)
        vertex, openai = requests
        self.assertTrue(
            vertex.url.path.endswith(
                "/locations/global/publishers/google/models/gemini-helium:generateContent"
            )
        )
        body = json.loads(vertex.content)
        self.assertEqual(body["system_instruction"]["parts"][0]["text"], "instructions")
        self.assertEqual(
            body["generationConfig"]["thinkingConfig"], {"thinkingLevel": "MINIMAL"}
        )
        body = json.loads(openai.content)
        self.assertEqual(body["model"], "gpt-6.3-astra")
        self.assertEqual(body["reasoning_effort"], "medium")
