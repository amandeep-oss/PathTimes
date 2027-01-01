import json
from decimal import Decimal
from unittest import TestCase
from unittest.mock import patch, Mock

import httpx
from google import genai
from google.oauth2.credentials import Credentials
from openai import OpenAI

from src.llm import providers, LlmSummarizer, LlmType
from src.llm.summarizer import RULES

OUTPUT = json.dumps(
    dict(summary="Delays.", affected_lines=["NWK_WTC"], affected_stations=[])
)


class NativeTests(TestCase):
    def test_helium_request_and_thinking_tokens(self):
        client = genai.Client(
            vertexai=True,
            credentials=Credentials("fake"),
            project="test",
            location="global",
        )
        lm = LlmSummarizer(LlmType.FAST)

        def send(request, *args, **kwargs):
            body = request.data
            self.assertEqual(
                body["systemInstruction"]["parts"][0]["text"],
                RULES + "\n" + lm.prompt,
            )
            config = body["generationConfig"]
            self.assertEqual(config["thinkingConfig"], {"thinkingLevel": "MINIMAL"})
            self.assertIn("affected_lines", config["responseSchema"]["required"])
            self.assertIn("gemini-helium", request.url)
            return Mock(
                headers={},
                response_stream=[
                    json.dumps(
                        {
                            "candidates": [
                                {
                                    "content": {
                                        "parts": [{"text": OUTPUT}],
                                        "role": "model",
                                    },
                                    "finishReason": "STOP",
                                }
                            ],
                            "usageMetadata": {
                                "promptTokenCount": 100,
                                "totalTokenCount": 150,
                                "thoughtsTokenCount": 20,
                            },
                        }
                    )
                ],
            )

        with (
            patch.object(providers, "vertex", return_value=client),
            patch.object(client._api_client, "_request", side_effect=send) as call,
        ):
            result = lm.summarize("NWK-WTC delayed")
        call.assert_called_once()
        self.assertEqual(result.summary_cost, Decimal("0.000525"))
        self.assertEqual(result.affected_area_cost, 0)
        self.assertEqual(result.affected_lines.affected_lines, ["NWK_WTC"])

    def test_astra_request(self):
        lm = LlmSummarizer(LlmType.SLOW)

        def send(request):
            body = json.loads(request.content)
            self.assertEqual(body["model"], "gpt-6.3-astra")
            self.assertEqual(body["reasoning"], {"effort": "medium"})
            self.assertEqual(body["instructions"], RULES + "\n" + lm.prompt)
            self.assertTrue(body["text"]["format"]["strict"])
            return httpx.Response(
                200,
                json=dict(
                    id="resp_test",
                    object="response",
                    model=body["model"],
                    status="completed",
                    usage=dict(input_tokens=100, output_tokens=50, total_tokens=150),
                    output=[
                        dict(
                            type="message",
                            role="assistant",
                            id="msg",
                            status="completed",
                            content=[
                                dict(type="output_text", text=OUTPUT, annotations=[])
                            ],
                        )
                    ],
                ),
            )

        client = OpenAI(
            api_key="fake",
            http_client=httpx.Client(transport=httpx.MockTransport(send)),
        )
        with patch.object(providers, "openai_client", return_value=client) as call:
            result = lm.summarize("NWK-WTC delayed")
        call.assert_called_once()
        self.assertEqual(result.summary_cost, Decimal("0.0028"))
