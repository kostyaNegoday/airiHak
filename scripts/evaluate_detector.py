"""Evaluate apple/banana/pear/orange detectors on a YOLO split with fixed-threshold counts."""
import argparse
import hashlib
import json
from collections import Counter
from math import isfinite
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image, ImageOps

from ml.detector import CLASSES, Detector

IOU_THRESHOLDS = np.arange(50, 100, 5) / 100


def ground_truth(path: Path, size: tuple[int, int]) -> list[tuple[int, np.ndarray]]:
    width, height = size
    objects = []
    for line in path.read_text().splitlines():
        if not line.strip():
            continue
        category, x, y, w, h = values = tuple(map(float, line.split()))
        left, top, right, bottom = x - w / 2, y - h / 2, x + w / 2, y + h / 2
        if (not all(map(isfinite, values)) or not category.is_integer()
                or not 0 <= category < len(CLASSES) or min(w, h) <= 0
                or min(left, top) < -1e-6 or max(right, bottom) > 1 + 1e-6):
            raise ValueError(f"Invalid annotation: {path}: {line}")
        normalized = np.clip([left, top, right, bottom], 0, 1)
        objects.append((int(category), normalized * [width, height, width, height]))
    return objects


def evaluation_fingerprint(images, label_dir):
    """Hash the exact input images and annotations in filename order."""
    manifest = hashlib.sha256()
    for path in images:
        manifest.update(path.name.encode("utf-8") + b"\0")
        for item in (path, label_dir / (path.stem + ".txt")):
            with item.open("rb") as stream:
                manifest.update(hashlib.file_digest(stream, "sha256").digest())
    return manifest.hexdigest()


def image_summary(path, detections, targets, thresholds, confidence):
    expected = Counter(category for category, _ in targets)
    kept = sorted(
        (item for item in detections if item["confidence"] >= thresholds.get(item["class_name"], confidence)),
        key=lambda item: item["confidence"],
        reverse=True,
    )
    predicted = Counter(item["class_id"] for item in kept)
    return {
        "file": path.name,
        "expected": {name: expected[category] for category, name in enumerate(CLASSES)},
        "predicted": {name: predicted[category] for category, name in enumerate(CLASSES)},
        "true_positives_at_iou50": int(match(kept, targets)[:, 0].sum()),
        "detections": kept,
    }


def iou(box, other):
    span = np.maximum(0, np.minimum(box[2:], other[2:]) - np.maximum(box[:2], other[:2]))
    intersection = np.prod(span)
    area = np.prod(box[2:] - box[:2]) + np.prod(other[2:] - other[:2]) - intersection
    return intersection / area if area else 0


def match(predictions, targets):
    """Match one truth to at most one prediction, in descending confidence order."""
    matches = np.zeros((len(predictions), len(IOU_THRESHOLDS)), dtype=bool)
    used = [set() for _ in IOU_THRESHOLDS]
    for row, prediction in enumerate(predictions):
        box = np.array(prediction["bbox_xyxy"])
        candidates = sorted(
            ((iou(box, truth), idx) for idx, (category, truth) in enumerate(targets)
             if category == prediction["class_id"]),
            reverse=True,
        )
        for col, threshold in enumerate(IOU_THRESHOLDS):
            for overlap, idx in candidates:
                if overlap < threshold:
                    break
                if idx not in used[col]:
                    used[col].add(idx)
                    matches[row, col] = True
                    break
    return matches


def calculate(rows, operating, select_threshold, select_per_class=False, fixed_class_thresholds=None):
    from ultralytics.utils.metrics import ap_per_class

    truth_ids = []
    prediction_ids = []
    confidences = []
    matches = []
    image_counts = []
    for predictions, targets in rows:
        predictions = sorted(predictions, key=lambda row: row["confidence"], reverse=True)
        flags = match(predictions, targets)
        true_classes = [category for category, _ in targets]
        predicted_classes = [prediction["class_id"] for prediction in predictions]
        scores = [prediction["confidence"] for prediction in predictions]
        truth_ids.extend(true_classes)
        prediction_ids.extend(predicted_classes)
        confidences.extend(scores)
        matches.extend(flags)
        image_counts.append((true_classes, predicted_classes, scores))
    preds = np.array(prediction_ids)
    scores = np.array(confidences)
    matched = np.array(matches, dtype=bool).reshape((-1, len(IOU_THRESHOLDS)))
    truths = Counter(truth_ids)
    if not truths and (select_threshold or select_per_class):
        raise ValueError("Threshold selection requires annotated positives")
    if truths:
        *_, ap, categories, _, _, _, _, _ = ap_per_class(matched, scores, preds, np.array(truth_ids), plot=False)
    else:
        ap, categories = np.empty((0, len(IOU_THRESHOLDS))), []
    by_ap = {int(category): values for category, values in zip(categories, ap)}

    def at(threshold):
        kept = scores >= threshold
        per_class = {}
        for category, name in enumerate(CLASSES):
            selected = (preds == category) & kept
            tp = int(matched[selected, 0].sum())
            fp = int(selected.sum()) - tp
            fn = truths[category] - tp
            per_class[name] = {
                "support": truths[category], "tp": tp, "fp": fp, "fn": fn,
                "precision": tp / (tp + fp) if tp + fp else (0 if truths[category] else None),
                "recall": tp / (tp + fn) if tp + fn else None,
                "f1": 2 * tp / (2 * tp + fp + fn) if tp + fn else None,
            }
        values = [row["f1"] for row in per_class.values() if row["f1"] is not None]
        return per_class, sum(values) / len(values) if values else None

    if select_threshold:
        operating = max((i / 100 for i in range(10, 81, 5)),
                        key=lambda candidate: (at(candidate)[1], -abs(candidate - operating)))
    class_thresholds = dict(fixed_class_thresholds or {})
    if select_per_class:
        options = [(i / 100, at(i / 100)[0]) for i in range(10, 86, 5)]
        class_thresholds.update({
            name: max(options, key=lambda item: (item[1][name]["f1"], -abs(item[0] - operating)))[0]
            for i, name in enumerate(CLASSES) if truths[i]
        })
    def target_threshold(class_id):
        return class_thresholds.get(CLASSES[class_id], operating)

    per_class, macro = at(np.array([target_threshold(int(class_id)) for class_id in preds]))
    errors_total = []
    errors_per_class = []
    for target_ids, predicted, image_scores in image_counts:
        gt = Counter(target_ids)
        selected = Counter(category for category, score in zip(predicted, image_scores) if score >= target_threshold(category))
        errors_total.append(abs(sum(selected.values()) - len(target_ids)))
        errors_per_class.extend(abs(selected[i] - gt[i]) for i in range(len(CLASSES)))
    for category, name in enumerate(CLASSES):
        values = by_ap.get(category)
        per_class[name]["ap50"] = float(values[0]) if values is not None else None
        per_class[name]["ap50_95"] = float(values.mean()) if values is not None else None
    negative_flags = [any(score >= target_threshold(category) for category, score in zip(predicted, scores))
                      for true_classes, predicted, scores in image_counts if not true_classes]
    return {
        "images": len(rows), "negative_images": len(negative_flags),
        "negative_images_with_false_positives": sum(negative_flags),
        "negative_image_false_positive_rate": sum(negative_flags) / len(negative_flags) if negative_flags else None,
        "map50": float(ap[:, 0].mean()) if len(ap) else None,
        "map50_95": float(ap.mean()) if len(ap) else None,
        "confidence_threshold": operating, "class_thresholds": class_thresholds,
        "matching_iou": 0.50, "macro_f1": macro,
        "macro_f1_over_present_classes": len(truths),
        "mae_count_total": sum(errors_total) / len(errors_total),
        "mae_count_per_image_class": sum(errors_per_class) / len(errors_per_class), "per_class": per_class,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, required=True)
    parser.add_argument("--split", choices=("train", "val", "test"), default="val")
    parser.add_argument("--flat", action="store_true", help="Use flat images/labels folders for a dedicated holdout")
    parser.add_argument("--prefix", default="")
    parser.add_argument("--weights", type=Path, nargs="+", required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--confidence", type=float, default=0.25)
    parser.add_argument("--select-threshold", action="store_true", help="Tune Macro F1 on this split, never use on held-out test")
    parser.add_argument("--select-per-class", action="store_true", help="Tune per-class F1 on val only")
    parser.add_argument("--class-thresholds", type=Path, help="JSON object of already frozen class thresholds")
    parser.add_argument("--image-size", type=int, default=416)
    parser.add_argument("--device", default="cpu")
    args = parser.parse_args()
    image_dir = args.dataset / "images"
    label_dir = args.dataset / "labels"
    if not args.flat:
        image_dir /= args.split
        label_dir /= args.split
    images = sorted(p for p in image_dir.glob(args.prefix + "*")
                    if p.suffix.lower() in {".jpg", ".jpeg", ".png"})
    if not images:
        parser.error("No validation images")
    fixed = json.loads(args.class_thresholds.read_text()) if args.class_thresholds else {}
    if set(fixed) - set(CLASSES) or any(not 0 <= t <= 1 for t in fixed.values()):
        parser.error("Class thresholds must map supported fruit names to numbers in [0,1]")
    if fixed and args.select_per_class:
        parser.error("Select thresholds on val or use already fixed values")
    if not 0 <= args.confidence <= 1:
        parser.error("--confidence must be in [0,1]")
    if (args.select_threshold or args.select_per_class) and args.split != "val":
        parser.error("Only choose thresholds on the validation split")
    fingerprint = evaluation_fingerprint(images, label_dir)
    report = {}
    with TemporaryDirectory() as directory:
        config = Path(directory) / "inference.json"
        config.write_text(json.dumps({"image_size": args.image_size,
                                      "confidence_threshold": 0.001, "iou_threshold": 0.7}))
        for path in args.weights:
            detector = Detector(path, config, args.device)
            scans, times = [], []
            for image_path in images:
                with Image.open(image_path) as source:
                    image = ImageOps.exif_transpose(source).convert("RGB")
                targets = ground_truth(label_dir / (image_path.stem + ".txt"), image.size)
                result, inference = detector.predict(image)
                scans.append((result, targets))
                times.append(inference["duration_ms"])
            metrics = calculate(scans, args.confidence, args.select_threshold, args.select_per_class, fixed)
            metrics["negative_cases"] = [
                {"file": image_path.name,
                 "false_positives": [item for item in detections if item["confidence"] >= metrics["class_thresholds"].get(
                     item["class_name"], metrics["confidence_threshold"])]}
                for image_path, (detections, targets) in zip(images, scans) if not targets
            ]
            metrics.update(weights_sha256=detector.model_sha256, median_detector_ms=median(times),
                           p95_detector_ms=float(np.percentile(times, 95)), dataset_sha256=fingerprint,
                           image_size=args.image_size, device=args.device,
                           nms_iou=0.7, named_classes=[item[1] for item in detector.labels.values()])
            metrics["image_counts"] = [
                image_summary(image, detections, targets, metrics["class_thresholds"], metrics["confidence_threshold"])
                for image, (detections, targets) in zip(images, scans)
            ]
            report[str(path)] = metrics
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2) + "\n")
    for path, metrics in report.items():
        print(path, {key: metrics[key] for key in ("map50", "map50_95", "macro_f1", "confidence_threshold", "mae_count_total")})


if __name__ == "__main__":
    main()
