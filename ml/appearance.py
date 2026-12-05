"""CPU-only visual freshness baseline; never a food-safety assessment."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image


def _features(image: Image.Image) -> np.ndarray:
    """Low-cost HSV histogram and HOG descriptor from a centered 96px image."""
    rgb = np.asarray(image.convert("RGB").resize((96, 96), Image.Resampling.BILINEAR), dtype=np.float32) / 255
    maximum = rgb.max(axis=2)
    minimum = rgb.min(axis=2)
    delta = maximum - minimum
    hue = np.zeros_like(maximum)
    mask = delta > 1e-6
    is_max_r = (maximum == rgb[:, :, 0]) & mask
    is_max_g = (maximum == rgb[:, :, 1]) & mask
    is_max_b = (maximum == rgb[:, :, 2]) & mask
    hue[is_max_r] = ((rgb[:, :, 1] - rgb[:, :, 2])[is_max_r] / delta[is_max_r]) % 6
    hue[is_max_g] = (rgb[:, :, 2] - rgb[:, :, 0])[is_max_g] / delta[is_max_g] + 2
    hue[is_max_b] = (rgb[:, :, 0] - rgb[:, :, 1])[is_max_b] / delta[is_max_b] + 4
    hsv = np.stack((hue / 6, np.where(maximum > 0, delta / np.maximum(maximum, 1e-6), 0), maximum), axis=2)
    hist, _ = np.histogramdd(hsv.reshape(-1, 3), bins=(8, 4, 4), range=((0, 1), (0, 1), (0, 1)))
    hist = hist.astype(np.float32).ravel()
    hist /= max(hist.sum(), 1)

    gray = (rgb[:, :, 0] * .299 + rgb[:, :, 1] * .587 + rgb[:, :, 2] * .114)
    gray = np.asarray(Image.fromarray((gray * 255).astype(np.uint8)).resize((64, 64), Image.Resampling.BILINEAR), dtype=np.float32) / 255
    gy, gx = np.gradient(gray)
    magnitude = np.hypot(gx, gy)
    angle = np.mod(np.arctan2(gy, gx), np.pi)
    hog = np.zeros((8, 8, 9), dtype=np.float32)
    bin_id = np.minimum((angle / np.pi * 9).astype(np.int32), 8)
    for cy in range(8):
        for cx in range(8):
            ys, xs = slice(cy * 8, (cy + 1) * 8), slice(cx * 8, (cx + 1) * 8)
            hog[cy, cx] = np.bincount(bin_id[ys, xs].ravel(), weights=magnitude[ys, xs].ravel(), minlength=9)[:9]
    hog = hog.ravel()
    hog /= max(float(np.linalg.norm(hog)), 1e-6)
    return np.concatenate((hist, hog)).astype(np.float32)


@dataclass
class AppearanceModel:
    """One independent fresh/rotten classifier per supported fruit."""

    models: dict[str, Any]
    source: str = "user2036/fruit-freshness-dataset-v1 v2 (CC0)"

    @classmethod
    def load(cls, path: str | Path) -> "AppearanceModel":
        import joblib
        return joblib.load(path)

    def predict(self, image: Image.Image, fruit: str) -> dict:
        if fruit not in self.models:
            return {"state": "unknown", "score": None, "confidence": None,
                    "reason": "unsupported_fruit"}
        model = self.models[fruit]
        features = _features(image).reshape(1, -1)
        scores = model.decision_function(features)
        # A signed margin is not a calibrated probability. Keep confidence null.
        margin = float(scores[0])
        state = "rotten" if margin >= 0 else "fresh"
        return {"state": state, "score": margin, "confidence": None,
                "reason": "visual_binary_dataset_only",
                "disclaimer": "Visual estimate only; not food-safety advice."}


def image_features(path: str | Path) -> np.ndarray:
    with Image.open(path) as image:
        return _features(image)
