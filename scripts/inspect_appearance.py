"""Research-only visual condition check on fruit crops from the pinned detector."""
import argparse
import json
from hashlib import file_digest
from pathlib import Path

import numpy as np

from backend.detection import analyze_image
from ml.appearance import _features
from ml.detector import Detector


def estimate(image, model):
    if model is None:
        return {"state": "unknown", "confidence": None, "reason": "unsupported_fruit"}
    features = (_features(image) - np.asarray(model["scaler_mean"])) / np.asarray(model["scaler_scale"])
    squared_distance = np.square(np.asarray(model["support_vectors"]) - features).sum(axis=1)
    kernel = np.exp(-model["gamma"] * squared_distance)
    score = float(kernel @ np.asarray(model["dual_coef"]).ravel() + np.asarray(model["intercept"]).item())
    # No condition claim for crops close to the uncalibrated decision boundary.
    label = "unknown" if abs(score) < 0.25 else model["classes"][int(score >= 0)]
    return {"state": label, "score": score, "confidence": None, "reason": "visual_binary_dataset_only"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("photo", type=Path)
    parser.add_argument("checkpoint", type=Path, help="Portable JSON exported by appearance_experiment")
    parser.add_argument("--weights", type=Path, default=Path("var/artifacts/models/fruit-detector.pt"))
    parser.add_argument("--config", type=Path, default=Path("ml/fruit-detector-v1.json"))
    args = parser.parse_args()
    mime = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg"}.get(args.photo.suffix.lower())
    if not mime or args.photo.stat().st_size > 15_728_640:
        parser.error("Use a JPEG or PNG of at most 15 MiB")
    detector = Detector(args.weights, args.config, "cpu")
    states = json.loads(args.checkpoint.read_text())
    if states["schema_version"] != 1:
        parser.error("Unsupported appearance checkpoint schema")
    with args.checkpoint.open("rb") as stream:
        checkpoint_hash = file_digest(stream, "sha256").hexdigest()
    image, detections, counts, info = analyze_image(detector, args.photo.read_bytes(), mime, 25_000_000)
    for detection in detections:
        crop = image.crop(tuple(detection["bbox_xyxy"]))
        source = detection["class_name"]
        detection["appearance_experiment"] = {
            "ripeness": "unknown", "material": "unknown", "cut_state": "unknown",
            "visual_condition": estimate(crop, states["models"].get(source)),
        }
    print(json.dumps({"experimental": True, "counts": counts, "detections": detections,
                      "inference": info, "appearance_sha256": checkpoint_hash}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
