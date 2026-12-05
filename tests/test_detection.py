import unittest
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import create_engine

from backend.main import create_app
from backend.settings import Settings
from backend.database import metadata


def photo(format: str, size: tuple[int, int] = (12, 8), orientation: int = 1) -> bytes:
    output = BytesIO()
    exif = Image.Exif()
    exif[274] = orientation
    Image.new("RGB", size).save(output, format, exif=exif)
    return output.getvalue()


class DetectionTests(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(TemporaryDirectory())
        weights = Path(directory) / "test.pt"
        weights.touch()
        init = self.enterContext(patch("backend.main.Detector"))
        self.predict = init.return_value.predict
        self.predict.return_value = ([], {})
        database_path = Path(directory) / "test.db"
        def make_test_engine(_settings):
            engine = create_engine(f"sqlite:///{database_path}")
            metadata.create_all(engine)
            return engine
        self.enterContext(patch("backend.main.make_engine", side_effect=make_test_engine))
        settings = Settings(
            _env_file=None, postgres_password="local-test-password", model_weights_path=weights,
            max_upload_bytes=1024, max_image_pixels=100, media_root=Path(directory) / "media",
        )
        self.settings = settings
        self.client = self.enterContext(TestClient(create_app(settings)))

    def test_rotated_jpeg_preview_matches_model_coordinates(self):
        self.predict.return_value = ([{
            "class_id": 1, "class_name": "banana", "confidence": 0.8,
            "bbox_xyxy": [0.0, 0.0, 7.0, 10.0],
        }], {})
        response = self.client.post("/api/detections", files={
            "file": ("client.jpg", photo("JPEG", orientation=6), "image/jpeg"),
        })
        self.assertEqual(response.status_code, 200, response.text)
        scene = response.json()
        self.assertEqual(scene["counts"], {"apple": 0, "banana": 1, "pear": 0, "orange": 0})
        self.assertEqual((scene["image"]["width"], scene["image"]["height"]), (8, 12))
        self.assertEqual(self.predict.call_args.args[0].size, (8, 12))
        preview = self.client.get(scene["image"]["url"])
        self.assertEqual(preview.status_code, 200)
        self.assertEqual(preview.headers["content-type"], "image/png")
        with Image.open(BytesIO(preview.content)) as image:
            self.assertEqual(image.size, (8, 12))
            self.assertIsNone(image.getexif().get(274))

    def test_rejects_invalid_and_oversized_inputs_before_inference(self):
        for data, mime, status, code in (
            (b"broken", "image/jpeg", 422, "invalid_image"),
            (photo("PNG"), "image/jpeg", 415, "unsupported_image"),
            (photo("PNG", (11, 10)), "image/png", 413, "upload_too_large"),
            (b"x" * 1025, "image/png", 413, "upload_too_large"),
            (b"x" * 70_000, "image/png", 413, "upload_too_large"),
        ):
            with self.subTest(status=status, data_length=len(data)):
                response = self.client.post("/api/detections", files={"file": ("photo", data, mime)})
                self.assertEqual(response.status_code, status, response.text)
                self.assertEqual(response.json()["error"]["code"], code)
        self.predict.assert_not_called()

    def test_save_history_detail_export_and_media_survive_app_restart(self):
        response = self.client.post("/api/detections", files={
            "file": ("client.png", photo("PNG"), "image/png"),
        })
        self.assertEqual(response.status_code, 200, response.text)
        draft = response.json()
        self.assertEqual(self.client.get("/api/scenes").json(), {"items": [], "total": 0})
        saved = self.client.post(f"/api/scenes/{draft['id']}/save", json={})
        self.assertEqual(saved.status_code, 200, saved.text)
        self.assertEqual(saved.json()["status"], "saved")
        self.assertIsNotNone(saved.json()["saved_at"])
        self.assertEqual(self.client.post(f"/api/scenes/{draft['id']}/save", json={}).json(), saved.json())
        self.assertEqual(self.predict.call_count, 1)
        history = self.client.get("/api/scenes").json()
        self.assertEqual((history["total"], history["items"][0]["id"]), (1, draft["id"]))
        self.assertEqual(self.client.get(f"/api/scenes/{draft['id']}").json(), saved.json())
        export = self.client.post("/api/exports", json={"ids": [draft["id"], draft["id"]], "format": "json"})
        self.assertEqual(export.status_code, 200)
        self.assertEqual(len(export.json()["items"]), 1)
        self.assertIn("attachment", export.headers["content-disposition"])
        self.assertEqual(self.client.get(draft["image"]["url"]).status_code, 200)
        # A second app over the same database and media directory sees the durable scene.
        restarted = self.enterContext(TestClient(create_app(self.settings)))
        self.assertEqual(restarted.get("/api/scenes").json()["items"][0]["id"], draft["id"])
        self.assertEqual(restarted.get(draft["image"]["url"]).status_code, 200)
