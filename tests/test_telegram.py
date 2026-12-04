import json
import unittest
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from unittest.mock import patch

import httpx
from anyio import sleep_forever
from fastapi.testclient import TestClient
from PIL import Image

from backend.main import create_app
from backend.settings import Settings
from backend.telegram import Telegram, handle_message


class TelegramTests(unittest.IsolatedAsyncioTestCase):
    async def test_photo_flows_through_detector_to_text_only_reply(self):
        image = Image.new("RGB", (240, 160), "gray")
        payload = BytesIO()
        image.save(payload, "JPEG")
        calls = []

        def transport(request):
            calls.append(request)
            method = request.url.path.rsplit("/", 1)[-1]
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
        self.assertEqual(len(calls), 3)

    async def test_start_explains_the_photo_flow_without_running_model(self):
        def transport(request):
            self.assertTrue(request.url.path.endswith("/sendMessage"))
            reply = json.loads(request.content)
            self.assertEqual(reply["chat_id"], 123)
            self.assertIn("Привет! Пришли фото", reply["text"])
            self.assertIn("JPEG/PNG", reply["text"])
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
