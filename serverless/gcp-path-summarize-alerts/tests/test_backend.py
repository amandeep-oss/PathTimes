import json
import os
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch, Mock

import httpx
from openai import OpenAI

os.environ["PROJECT_ID"] = "local-test"
os.environ["FIRESTORE_EMULATOR_HOST"] = "localhost:8999"

from main import app
from src import cache_view, http_handler, pro_worker
from src.cache import FirestoreCache, client_ttl, versioned_key
from src.llm.group import decode
from src.llm import stadium, LlmSummarizer, LlmType
from src.models import AlertSummaryContainer, PathStation
from src.version import inference_version

NOTICE = "Event at Sports Illustrated Stadium tonight at 7:30 PM."
URL = "https://www.newyorkredbulls.com/schedule"
NOW = datetime(2026, 7, 1, 23, 59, tzinfo=stadium.EASTERN)


def summary():
    return AlertSummaryContainer(
        text="Extra trains.",
        affected_stations=None,
        affected_lines=None,
        summary_cost=Decimal("0.003"),
        affected_area_cost=Decimal("0.001"),
    )


class BackendTests(TestCase):
    @patch.dict(os.environ, TASK_CALLER_EMAIL="caller@example.com")
    @patch("src.tasks.tasks_v2.CloudTasksClient")
    @patch("src.tasks.time.time", return_value=600)
    def test_authenticated_task_and_duplicate(self, clock, factory):
        from google.api_core.exceptions import AlreadyExists
        from src.tasks import enqueue_pro_task

        client = factory.return_value
        client.queue_path.return_value = "projects/test/locations/us-central1/queues/q"
        client.create_task.side_effect = [Mock(), AlreadyExists("duplicate"), Mock()]
        args = dict(
            text="NWK-WTC delay",
            cache_key="b:version:example",
            project_id="test",
            region="us-central1",
            queue_id="q",
            worker_url="https://worker.run.app/pro-worker",
        )
        enqueue_pro_task(**args)
        enqueue_pro_task(**args)
        clock.return_value += 300
        enqueue_pro_task(**args)
        first, duplicate, retry = [
            c.kwargs["request"]["task"] for c in client.create_task.call_args_list
        ]
        self.assertEqual(first.name, duplicate.name)
        self.assertNotEqual(first.name, retry.name)
        token = first.http_request.oidc_token
        self.assertEqual(token.audience, "https://worker.run.app")
        self.assertEqual(token.service_account_email, "caller@example.com")

    def test_cache_version(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "llm").mkdir()
            for file in (
                "models.py",
                "settings.py",
                "version.py",
                "llm/model.py",
                "llm/prompt.txt",
            ):
                (root / file).touch()
            version = inference_version(root)
            (root / "cache_view.py").touch()
            self.assertEqual(version, inference_version(root))
            for file in ("llm/prompt.txt", "llm/model.py"):
                (root / file).write_text("modified")
                self.assertNotEqual(version, inference_version(root))
                version = inference_version(root)

    def test_midnight(self):
        later = NOW + timedelta(minutes=2)
        self.assertNotEqual(versioned_key(NOTICE, NOW), versioned_key(NOTICE, later))
        self.assertEqual(
            versioned_key("ordinary", NOW), versioned_key("ordinary", later)
        )
        self.assertEqual(client_ttl(NOTICE, NOW, 86400), 60)
        self.assertEqual(client_ttl("ordinary", NOW, 86400), 86400)

    def test_worker_uses_same_version_and_prefix(self):
        with (
            patch.object(http_handler, "CACHE") as cache,
            patch.object(http_handler, "enqueue_pro_task") as enqueue,
            patch.object(http_handler, "_CHEAP_SUMMARIZER") as fast,
            patch.object(pro_worker, "CACHE") as worker,
            patch.object(pro_worker, "_PRO_SUMMARIZER") as slow,
        ):
            cache.cheap_ttl_seconds = 300
            cache.get_expensive.return_value = cache.get_cheap.return_value = None
            worker.get_expensive.return_value = None
            fast.summarize.return_value = slow.summarize.return_value = summary()
            client = app.test_client()
            self.assertEqual(
                client.get(
                    "/summarize",
                    query_string={"text": "hello", "cache_key_prefix": "b"},
                ).status_code,
                200,
            )
            key = enqueue.call_args.kwargs["cache_key"]
            self.assertTrue(key.startswith("b:"))
            self.assertEqual(key, cache.store_cheap.call_args.args[0])
            self.assertEqual(client.post("/pro-worker").status_code, 404)
            self.assertEqual(client.get("/cache").status_code, 404)
            self.assertEqual(client.post("/cache").status_code, 404)
            self.enterContext(patch.dict(os.environ, SERVICE_ROLE="worker"))
            self.assertEqual(client.get("/summarize").status_code, 404)
            task = {"text": "hello", "cache_key": key}
            self.assertEqual(client.post("/pro-worker", json=task).json["status"], "ok")
            self.assertEqual(key, worker.store_expensive.call_args.args[0])
            worker.get_expensive.return_value = True
            self.assertEqual(
                client.post("/pro-worker", json=task).json["status"], "cached"
            )
            task["cache_key"] = "old"
            self.assertEqual(
                client.post("/pro-worker", json=task).json["status"], "obsolete"
            )
            slow.summarize.assert_called_once()

    def test_group_transport(self):
        latest = {"time": 20000000, "text": "NWK-WTC resuming normal service."}
        old = {"time": 19900000, "text": "NWK-WTC delayed."}
        client = app.test_client()
        for bad in (
            [latest],
            [old, old],
            [old] * 4,
            [{"time": 0, "text": "old"}],
            [dict(old, text="  ")],
        ):
            self.assertEqual(
                client.post(
                    "/summarize", json=dict(latest=latest, history=bad)
                ).status_code,
                400,
            )
        self.assertEqual(
            client.get("/summarize?text=PATH_GROUP_V1:broken").status_code, 400
        )
        with (
            patch.object(http_handler, "CACHE") as cache,
            patch.object(http_handler, "enqueue_pro_task") as enqueue,
            patch.object(http_handler, "_CHEAP_SUMMARIZER") as fast,
            patch.object(pro_worker, "CACHE") as worker,
            patch.object(pro_worker, "_PRO_SUMMARIZER") as slow,
        ):
            cache.cheap_ttl_seconds = 300
            cache.get_expensive.return_value = cache.get_cheap.return_value = None
            worker.get_expensive.return_value = None
            fast.summarize.return_value = slow.summarize.return_value = summary()
            keys = []
            for history in ([], [old]):
                body = dict(latest=latest, history=history)
                response = client.post("/summarize?cache_key_prefix=b", json=body)
                self.assertEqual(response.status_code, 200)
                text = enqueue.call_args.kwargs["text"]
                self.assertEqual(decode(text).model_dump(), body)
                self.assertEqual(fast.summarize.call_args.args[0], text)
                keys.append(enqueue.call_args.kwargs["cache_key"])
            self.assertNotEqual(*keys)
            self.assertTrue(keys[-1].startswith("b:"))
            with patch.dict(os.environ, SERVICE_ROLE="worker"):
                task = dict(text=text, cache_key=keys[-1])
                self.assertEqual(
                    client.post("/pro-worker", json=task).json["status"], "ok"
                )
                self.assertEqual(slow.summarize.call_args.args[0], text)

    def test_lookup_with_mock_http(self):
        event = dict(
            name="Home vs Away",
            event_type="soccer match",
            start_et="2026-07-01 19:30",
            source_url=URL,
        )

        def respond(request):
            payload = json.loads(request.content)
            self.assertEqual(payload["tools"][0]["type"], "web_search")
            self.assertEqual(payload["model"], "gpt-6.3-astra")
            self.assertEqual(payload["reasoning"], {"effort": "medium"})
            return httpx.Response(
                200,
                json={
                    "id": "resp_1",
                    "object": "response",
                    "model": "gpt-6.3-astra",
                    "status": "completed",
                    "usage": {
                        "input_tokens": 1000,
                        "output_tokens": 100,
                        "total_tokens": 1100,
                    },
                    "output": [
                        {
                            "type": "web_search_call",
                            "id": "ws",
                            "status": "completed",
                            "action": {
                                "type": "search",
                                "query": "event",
                                "sources": [{"type": "url", "url": URL}],
                            },
                        },
                        {
                            "type": "message",
                            "role": "assistant",
                            "id": "msg",
                            "status": "completed",
                            "content": [
                                {
                                    "type": "output_text",
                                    "text": json.dumps({"event": event}),
                                    "annotations": [],
                                }
                            ],
                        },
                    ],
                },
            )

        def fake_client(**kwargs):
            return OpenAI(
                api_key="local",
                http_client=httpx.Client(transport=httpx.MockTransport(respond)),
            )

        with patch.object(stadium, "OpenAI", fake_client):
            match, cost = stadium.lookup_event(NOTICE, NOW)
            self.assertEqual(match.name, "Home vs Away")
            self.assertEqual(cost, Decimal("0.022"))
            event["source_url"] = URL + "/unverified"
            self.assertIsNone(stadium.lookup_event(NOTICE, NOW)[0])

    @patch.object(stadium, "OPENAI_API_KEY", "local")
    def test_enrichment_and_fallback(self):
        event = stadium.Event(
            name="Home vs Away",
            event_type="soccer match",
            start_et="2099-07-01 19:30",
            source_url=URL,
        )
        result = summary()
        with patch.object(
            stadium, "lookup_event", return_value=(event, Decimal("0.01"))
        ):
            mismatch = summary()
            stadium.enrich_stadium(mismatch, NOTICE)
            self.assertEqual(mismatch.text, summary().text)
            stadium.enrich_stadium(result, "July 1 event at Red Bull Arena")
        self.assertIn("Extra trains. Home vs Away", result.text)
        self.assertIn("7:30 PM ET", result.text)
        self.assertEqual(result.affected_stations.affected_stations, [PathStation.HAR])
        for failure in [TimeoutError(), (None, Decimal("0.01"))]:
            unchanged = summary()
            with patch.object(stadium, "lookup_event", side_effect=[failure]):
                stadium.enrich_stadium(unchanged, NOTICE)
            self.assertEqual(unchanged.text, summary().text)
            self.assertIsNone(unchanged.affected_stations)

    def test_background_only(self):
        with (
            patch("src.llm.summarizer.infer", return_value=(summary(), Mock())),
            patch("src.llm.summarizer.enrich_stadium") as lookup,
        ):
            LlmSummarizer(LlmType.FAST).summarize(NOTICE)
            slow = LlmSummarizer(LlmType.SLOW)
            slow.summarize("Elevator out of service")
            lookup.assert_not_called()
            slow.summarize("Event at Red Bull Arena")
            lookup.assert_called_once()

    @patch.dict(os.environ, SERVICE_ROLE="worker")
    def test_viewer(self):
        result = summary()
        result.stadium_cost = Decimal("0.01")
        doc = Mock(id="key")
        doc.to_dict.return_value = {"result": FirestoreCache.serialize_result(result)}
        with patch.object(cache_view, "DB") as db:
            db.collection.return_value.stream.return_value = [doc]
            page = app.test_client().get("/cache").text
        for value in [
            "Total $0.014000",
            "Areas $0.001000",
            "Summary $0.003000",
            "Stadium $0.010000",
        ]:
            self.assertIn(value, page)
        self.assertEqual(cache_view._cost_cell(None), "—")
        result.summary_cost = None
        self.assertIn("Subtotal", cache_view._cost_cell(result))
