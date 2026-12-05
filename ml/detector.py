from hashlib import file_digest, sha256
from io import BytesIO
from math import isfinite
from os import environ
from pathlib import Path
from time import perf_counter

from PIL import Image, ImageOps
from pydantic import BaseModel, ConfigDict, Field, model_validator

CLASSES = ("apple", "banana", "pear", "orange")
IMAGE_TYPES = {"JPEG": "image/jpeg", "PNG": "image/png"}
_OPEN_IMAGE = Image.open


class ImageError(ValueError):
    def __init__(self, status: int, code: str, message: str):
        super().__init__(message)
        self.status = status
        self.code = code


def decode_image(data: bytes, content_type: str, max_pixels: int) -> Image.Image:
    if content_type not in IMAGE_TYPES.values():
        raise ImageError(415, "unsupported_image", "Поддерживаются JPEG и PNG.")
    try:
        with _OPEN_IMAGE(BytesIO(data), formats=tuple(IMAGE_TYPES)) as image:
            if IMAGE_TYPES[image.format] != content_type:
                raise ImageError(415, "unsupported_image", "Формат файла не совпадает с типом изображения.")
            if image.width * image.height > max_pixels:
                raise ImageError(413, "upload_too_large", "Превышен лимит размера изображения.")
            image.verify()
        with _OPEN_IMAGE(BytesIO(data), formats=tuple(IMAGE_TYPES)) as image:
            normalized = ImageOps.exif_transpose(image).convert("RGB")
            normalized.info.clear()
            return normalized
    except Image.DecompressionBombError:
        raise ImageError(413, "upload_too_large", "Превышен лимит размера изображения.") from None
    except (OSError, SyntaxError, EOFError, ValueError) as exc:
        if isinstance(exc, ImageError):
            raise
        raise ImageError(422, "invalid_image", "Не удалось прочитать изображение.") from None


class Preset(BaseModel):
    model_config = ConfigDict(extra="forbid")
    image_size: int = Field(ge=32)
    confidence_threshold: float = Field(ge=0, le=1)
    iou_threshold: float = Field(ge=0, le=1)
    ambiguity_image_size: int | None = Field(default=None, ge=32, le=2048)

    @model_validator(mode="after")
    def validate_ambiguity_size(self):
        if self.ambiguity_image_size is not None and self.ambiguity_image_size <= self.image_size:
            raise ValueError("ambiguity_image_size must exceed image_size")
        return self


def _iou(first: dict, second: dict) -> float:
    ax1, ay1, ax2, ay2 = first["bbox_xyxy"]
    bx1, by1, bx2, by2 = second["bbox_xyxy"]
    intersection = max(0, min(ax2, bx2) - max(ax1, bx1)) * max(0, min(ay2, by2) - max(ay1, by1))
    union = (ax2 - ax1) * (ay2 - ay1) + (bx2 - bx1) * (by2 - by1) - intersection
    return intersection / union if union else 0.0


class Detector:
    def __init__(self, weights: Path, config: Path, device: str):
        if not weights.is_file() or weights.suffix != ".pt":
            raise FileNotFoundError("Local .pt weights are missing")
        raw_config = config.read_bytes()
        self.config = Preset.model_validate_json(raw_config)
        self.config_sha256 = sha256(raw_config).hexdigest()
        with weights.open("rb") as stream:
            self.model_sha256 = file_digest(stream, "sha256").hexdigest()
        environ["YOLO_AUTOINSTALL"] = "false"
        environ["YOLO_OFFLINE"] = "true"
        from ultralytics import YOLO, settings

        settings.update({"sync": False})
        self.model = YOLO(str(weights), task="detect")
        self.device = "cpu" if device == "auto" else device
        self.labels = {
            index: (CLASSES.index(name), name)
            for index, name in self.model.names.items() if name in CLASSES
        }
        if not self.labels:
            raise ValueError("The detector has no supported fruit classes")
        self.predict(Image.new("RGB", (64, 64)))

    def _predict(self, image: Image.Image, image_size: int, confidence: float) -> list[dict]:
        result = self.model.predict(
            image, device=self.device, imgsz=image_size,
            conf=confidence, iou=self.config.iou_threshold,
            classes=list(self.labels), verbose=False, save=False,
        )[0]
        detections = []
        if result.boxes is not None:
            for coords, score, source_id in zip(
                result.boxes.xyxy.tolist(), result.boxes.conf.tolist(), result.boxes.cls.tolist()
            ):
                class_id, name = self.labels[int(source_id)]
                x1, y1, x2, y2 = coords
                if not all(map(isfinite, (*coords, score))):
                    continue
                x1, x2 = (max(0.0, min(x, image.width)) for x in (x1, x2))
                y1, y2 = (max(0.0, min(y, image.height)) for y in (y1, y2))
                if x1 < x2 and y1 < y2:
                    detections.append(dict(class_id=class_id, class_name=name, confidence=score,
                                           bbox_xyxy=[x1, y1, x2, y2]))
        return detections

    def predict(self, image: Image.Image) -> tuple[list[dict], dict]:
        start = perf_counter()
        threshold = self.config.confidence_threshold
        adaptive = self.config.ambiguity_image_size is not None
        image_size = self.config.image_size
        candidates = self._predict(image, image_size, max(0, threshold - .15) if adaptive else threshold)
        detections = [item for item in candidates if item["confidence"] >= threshold] if adaptive else candidates
        ambiguous = adaptive and any(
            accepted["confidence"] <= .65
            and other["class_id"] != accepted["class_id"]
            and 0 <= accepted["confidence"] - other["confidence"] <= .15 + 1e-12
            and _iou(accepted, other) >= .80
            for accepted in detections for other in candidates
        )
        if ambiguous:
            image_size = self.config.ambiguity_image_size
            second = self._predict(image, image_size, threshold)
            detections = []
            for candidate in sorted(second, key=lambda item: item["confidence"], reverse=True):
                if candidate["confidence"] >= threshold and not any(
                    candidate["class_id"] != kept["class_id"] and _iou(candidate, kept) >= .85
                    for kept in detections
                ):
                    detections.append(candidate)
        metadata = {
            "model_sha256": self.model_sha256,
            "config_sha256": self.config_sha256,
            "confidence_threshold": self.config.confidence_threshold,
            "supported_classes": [name for name in CLASSES if any(label == name for _, label in self.labels.values())],
            "duration_ms": round((perf_counter() - start) * 1000),
        }
        if adaptive:
            metadata["image_size"] = image_size
        return detections, metadata
