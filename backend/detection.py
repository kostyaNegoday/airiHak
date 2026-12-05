from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from fastapi import Request
from PIL import Image
from starlette.datastructures import UploadFile
from starlette.formparsers import MultiPartException, MultiPartParser

from backend.fruit_report import build_fruit_report
from ml.detector import CLASSES, Detector, ImageError, decode_image


class BodyTooLarge(MultiPartException):
    pass


async def read_upload(request: Request, max_bytes: int) -> tuple[bytes, str]:
    if request.headers.get("content-type", "").split(";", 1)[0].lower() != "multipart/form-data":
        raise ImageError(400, "invalid_request", "Отправьте фотографию в поле file.")

    async def bounded_stream():
        total = 0
        async for chunk in request.stream():
            total += len(chunk)
            if total > max_bytes + 65_536:
                raise BodyTooLarge("Upload exceeds limit")
            yield chunk

    try:
        form = await MultiPartParser(request.headers, bounded_stream(), max_files=1, max_fields=0).parse()
    except BodyTooLarge:
        raise ImageError(413, "upload_too_large", "Файл превышает лимит.") from None
    except (MultiPartException, ValueError):
        raise ImageError(400, "invalid_request", "Некорректная загрузка файла.") from None
    try:
        file = form.get("file")
        if not isinstance(file, UploadFile):
            raise ImageError(422, "invalid_request", "Укажите файл в поле file.")
        data = await file.read(max_bytes + 1)
        if len(data) > max_bytes:
            raise ImageError(413, "upload_too_large", "Файл превышает лимит.")
        return data, file.content_type or ""
    finally:
        await form.close()


def analyze_image(detector: Detector, data: bytes, content_type: str, max_pixels: int
                  ) -> tuple[Image.Image, list[dict], dict[str, int], dict]:
    image = decode_image(data, content_type, max_pixels)
    detections, inference = detector.predict(image)
    counts = dict.fromkeys(CLASSES, 0)
    for detection in detections:
        counts[detection["class_name"]] += 1
    return image, detections, counts, inference


def analyze_telegram_image(detector: Detector, data: bytes, content_type: str, max_pixels: int
                           ) -> tuple[dict[str, int], list[str], dict]:
    image, detections, counts, inference = analyze_image(detector, data, content_type, max_pixels)
    return counts, inference["supported_classes"], build_fruit_report(image, detections)


def detect_scene(detector: Detector, media: Path, data: bytes, content_type: str,
                 max_pixels: int) -> dict:
    image, detections, counts, inference = analyze_image(detector, data, content_type, max_pixels)
    report = build_fruit_report(image, detections)
    for detection in detections:
        detection["id"] = str(uuid4())

    scene_id = str(uuid4())
    media.mkdir(parents=True, exist_ok=True)
    image.save(media / f"{scene_id}.png")
    return {
        "id": scene_id, "created_at": datetime.now(timezone.utc).isoformat(),
        "saved_at": None, "status": "draft",
        "image": {"url": f"/media/{scene_id}.png", "width": image.width, "height": image.height},
        "detections": detections, "counts": counts, "inference": inference,
        "fruit_report": report,
        "expected_counts": None, "comparison": None,
    }
