import json
import unittest
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from unittest.mock import AsyncMock, Mock, patch

import httpx
from anyio import sleep_forever
from fastapi.testclient import TestClient
from PIL import Image

from backend.main import create_app
from backend.settings import Settings
from backend.telegram import Telegram, TelegramError, handle_message


class TelegramTests(unittest.IsolatedAsyncioTestCase):
    async def test_photo_flows_through_detector_to_text_only_reply(self):
        image = Image.new("RGB", (240, 160), "gray")
        payload = BytesIO()
        image.save(payload, "JPEG")
        calls = []

        def transport(request):
            calls.append(request)
            method = request.url.path.rsplit("/", 1)[-1]
            if method == "sendChatAction":
                self.assertEqual(json.loads(request.content), {"chat_id": 123, "action": "typing"})
                return httpx.Response(200, json={"ok": True, "result": True})
            if method == "getFile":
                self.assertEqual(json.loads(request.content), {"file_id": "large"})
                return httpx.Response(200, json={"ok": True, "result": {"file_path": "photos/photo.jpg"}})
            if method == "photo.jpg":
                return httpx.Response(200, content=payload.getvalue())
            self.assertEqual(method, "sendMessage")
            self.assertEqual(request.headers["content-type"], "application/json")
            reply = json.loads(request.content)
            self.assertIn("Бананы: 1", reply["text"])
            self.assertIn("Груши: 1", reply["text"])
            self.assertNotIn("пока не распознаются", reply["text"])
            self.assertEqual(reply["reply_parameters"]["message_id"], 42)
            self.assertNotIn("photo", reply)
            return httpx.Response(200, json={"ok": True, "result": {}})

        async def analyze(data, mime):
            self.assertEqual(data, payload.getvalue())
            self.assertEqual(mime, "image/jpeg")
            return {"apple": 0, "banana": 1, "pear": 1, "orange": 0}, ["apple", "banana", "pear", "orange"]

        message = {"chat": {"type": "private", "id": 123}, "message_id": 42, "photo": [
            {"file_id": "small", "width": 80, "height": 80},
            {"file_id": "large", "width": 240, "height": 160},
        ]}
        async with httpx.AsyncClient(transport=httpx.MockTransport(transport)) as client:
            await handle_message(Telegram(client, "123:test"), message, analyze, 10_000)
        self.assertEqual([r.url.path.rsplit("/", 1)[-1] for r in calls],
                         ["sendChatAction", "getFile", "photo.jpg", "sendMessage"])

    async def test_start_explains_the_photo_flow_without_running_model(self):
        def transport(request):
            self.assertTrue(request.url.path.endswith("/sendMessage"))
            reply = json.loads(request.content)
            self.assertEqual(reply["chat_id"], 123)
            self.assertIn("Привет! Пришли фото", reply["text"])
            self.assertIn("JPEG/PNG", reply["text"])
            for fruit in ("яблоки", "бананы", "груши", "апельсины"):
                self.assertIn(fruit, reply["text"])
            self.assertIn("целых", reply["text"])
            self.assertIn("оригинала как файла", reply["text"])
            return httpx.Response(200, json={"ok": True, "result": {}})

        async def unexpected_analysis(*args):
            self.fail("Model must not run for /start")

        async with httpx.AsyncClient(transport=httpx.MockTransport(transport)) as client:
            await handle_message(Telegram(client, "123:test"), {
                "chat": {"type": "private", "id": 123}, "text": "/start payload",
            }, unexpected_analysis, 100)

    async def test_oversized_document_and_group_do_not_download_or_run_model(self):
        def transport(request):
            self.assertTrue(request.url.path.endswith("/sendMessage"))
            self.assertIn("слишком большое", json.loads(request.content)["text"])
            return httpx.Response(200, json={"ok": True, "result": {}})

        async def unexpected_analysis(*args):
            self.fail("Model must not run")

        message = {
            "chat": {"type": "private", "id": 123},
            "document": {"file_id": "oversized", "file_size": 101, "mime_type": "image/png"},
        }
        async with httpx.AsyncClient(transport=httpx.MockTransport(transport)) as client:
            bot = Telegram(client, "123:test")
            await handle_message(bot, message, unexpected_analysis, 100)
            message["chat"]["type"] = "group"
            await handle_message(bot, message, unexpected_analysis, 100)

    async def test_action_failure_does_not_block_scan_and_zero_is_success(self):
        events = []

        async def call(method, **kwargs):
            events.append(method)
            if method == "sendChatAction":
                raise TelegramError(503)
            self.assertIn("Фото обработано", kwargs["text"])
            self.assertIn("не обнаружены", kwargs["text"])
            self.assertNotIn("Не удалось", kwargs["text"])

        async def download(*args):
            events.append("download")
            return b"photo"

        async def analyze(*args):
            events.append("analyze")
            return dict.fromkeys(("apple", "banana", "pear", "orange"), 0), ["apple", "banana", "pear", "orange"]

        bot = Mock(call=AsyncMock(side_effect=call), download=AsyncMock(side_effect=download))
        await handle_message(bot, {"chat": {"type": "private", "id": 1},
                                  "document": {"file_id": "a", "mime_type": "image/png", "file_size": 10}},
                             analyze, 100)
        self.assertEqual(events, ["sendChatAction", "download", "analyze", "sendMessage"])

    async def test_help_and_unsupported_file_do_not_signal_processing(self):
        bot = Mock(call=AsyncMock(), download=AsyncMock())
        analyze = AsyncMock()
        for body in ({"text": "/help"}, {"document": {"file_id": "a", "mime_type": "application/pdf"}}):
            await handle_message(bot, {"chat": {"type": "private", "id": 1}, **body}, analyze, 100)
        self.assertEqual(bot.call.await_count, 2)
        for call in bot.call.await_args_list:
            self.assertEqual(call.args[0], "sendMessage")
            self.assertIn("целых", call.kwargs["text"])
            self.assertIn("оригинала как файла", call.kwargs["text"])
        bot.download.assert_not_awaited()
        analyze.assert_not_awaited()

    async def test_inference_failure_is_distinct_from_zero_result(self):
        bot = Mock(call=AsyncMock(), download=AsyncMock(return_value=b"photo"))
        await handle_message(bot, {"chat": {"type": "private", "id": 1},
                                  "document": {"file_id": "a", "mime_type": "image/png"}},
                             AsyncMock(side_effect=RuntimeError("inference failed")), 100)
        reply = bot.call.await_args.kwargs["text"]
        self.assertIn("Не удалось обработать", reply)
        self.assertNotIn("не обнаружены", reply)

    async def test_report_is_automatic_and_many_conditions_are_aggregated(self):
        bot = Mock(call=AsyncMock(), download=AsyncMock(return_value=b"photo"))
        report = {
            "rows": [{"class_name": "banana", "count": 10000, "mass_g": 1200000,
                      "kcal": 1068000, "protein_g": 13200, "fat_g": 3600, "carbs_g": 276000}],
            "total": {"mass_g": 1200000, "kcal": 1068000, "protein_g": 13200,
                      "fat_g": 3600, "carbs_g": 276000},
            "mass_basis": "typical_edible_mass",
            "condition": [{"class_name": "banana", "ordinal": i, "status": "green_peel"}
                          for i in range(10000)],
        }
        await handle_message(bot, {"chat": {"type": "private", "id": 1},
                                  "document": {"file_id": "a", "mime_type": "image/png"}},
                             AsyncMock(return_value=({"apple": 0, "banana": 10000, "pear": 0, "orange": 0},
                                                     ["apple", "banana", "pear", "orange"], report)), 100)
        self.assertEqual(bot.call.await_count, 2)  # typing + one complete answer
        text = bot.call.await_args.kwargs["text"]
        self.assertIn("Бананы: 10000", text)
        self.assertIn("Всего: ≈1200000 г, 1068000 ккал", text)
        self.assertIn("Б 13200.0 / Ж 3600.0 / У 276000.0 г", text)
        self.assertIn("зелёная кожура: 10000", text)
        self.assertIn("не измерена по фото", text)
        self.assertIn("нельзя подтвердить безопасность", text)
        self.assertLess(len(text), 4096)


class TelegramLifecycleTests(unittest.TestCase):
    def test_api_starts_and_stops_polling_with_detector(self):
        started = Event()
        cancelled = Event()
        calls = []

        async def fake_poll(token, analyze, max_bytes):
            calls.append((token, callable(analyze), max_bytes))
            started.set()
            try:
                await sleep_forever()
            finally:
                cancelled.set()

        with TemporaryDirectory() as directory:
            weights = Path(directory) / "fixture.pt"
            weights.touch()
            settings = Settings(
                _env_file=None, postgres_password="test-password", model_weights_path=weights,
                telegram_bot_token="123:test", max_upload_bytes=1024,
            )
            with patch("backend.main.Detector"), patch("backend.telegram.poll_telegram", fake_poll):
                with TestClient(create_app(settings)):
                    self.assertTrue(started.wait(3))
                self.assertTrue(cancelled.is_set())
        self.assertEqual(calls, [("123:test", True, 1024)])
