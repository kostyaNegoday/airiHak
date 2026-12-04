import unittest
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from fastapi.testclient import TestClient
from PIL import Image

from backend.main import create_app
from backend.settings import Settings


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
        settings = Settings(
            _env_file=None, postgres_password="local-test-password", model_weights_path=weights,
            max_upload_bytes=1024, max_image_pixels=100,
        )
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
