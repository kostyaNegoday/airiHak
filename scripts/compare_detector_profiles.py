"""Compare candidate weights with the live detector at their pinned operating points."""

import argparse
import json
from pathlib import Path
from statistics import median

from PIL import Image, ImageOps

from ml.detector import Detector
from scripts.evaluate_detector import calculate, evaluation_fingerprint, ground_truth

DATASETS = {
    "field": ("positive-field-test", ""),
    "negative-field": ("positive-field-test/negative", ""),
    "negative-reviewed": ("negative-field-reviewed-v2", ""),
    "kaggle": ("case_fruit_kaggle/yolo", "val"),
    "pear640": ("pear640/holdout", "test"),
}


def evaluate(detectors, root, split):
    labels = root / "labels" / split
    paths = sorted(path for path in (root / "images" / split).iterdir()
                   if path.suffix.lower() in {".jpg", ".jpeg", ".png"})
    if not paths:
        raise ValueError(f"No images in {root}")
    rows = {name: [] for name in detectors}
    durations = {name: [] for name in detectors}
    for path in paths:
        with Image.open(path) as source:
            image = ImageOps.exif_transpose(source).convert("RGB")
        expected = ground_truth(labels / f"{path.stem}.txt", image.size)
        for name, detector in detectors.items():
            items, metadata = detector.predict(image)
            rows[name].append((items, expected))
            durations[name].append(metadata["duration_ms"])

    result = {"dataset_sha256": evaluation_fingerprint(paths, labels)}
    for name, detector in detectors.items():
        scores = calculate(rows[name], detector.config.confidence_threshold, False)
        # Predictions are clipped at the deployed confidence. AP is unsuitable here.
        for key in ("map50", "map50_95"):
            del scores[key]
        for values in scores["per_class"].values():
            values.pop("ap50", None)
            values.pop("ap50_95", None)
        scores["scenes"] = [
            {"file": path.name, "expected": len(expected), "predicted": len(items)}
            for path, (items, expected) in zip(paths, rows[name])
        ]
        scores["median_ms"] = median(durations[name])
        result[name] = scores
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--weights", type=Path, required=True)
    parser.add_argument("--candidate-config", type=Path, default=Path("ml/fruit-detector-adaptive.json"))
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--extra", nargs=2, metavar=("NAME", "FLAT_DATASET"), action="append", default=[])
    args = parser.parse_args()
    if args.out.exists():
        parser.error("--out must be a new file")

    detectors = {
        "live_v1": Detector(Path("var/artifacts/models/fruit-detector.pt"),
                            Path("ml/fruit-detector-adaptive.json"), "cpu"),
        "candidate": Detector(args.weights, args.candidate_config, "cpu"),
    }
    dataset_root = Path("var/datasets")
    datasets = {name: (dataset_root / folder, split) for name, (folder, split) in DATASETS.items()}
    for name, root in args.extra:
        if name in datasets:
            parser.error(f"Duplicate dataset name: {name}")
        datasets[name] = (Path(root), "")

    report = {
        "models": {name: {"weights_sha256": model.model_sha256, "config_sha256": model.config_sha256}
                   for name, model in detectors.items()},
        "sets": {},
    }
    for name, (root, split) in datasets.items():
        scores = evaluate(detectors, root, split)
        report["sets"][name] = scores
        for model in detectors:
            row = scores[model]
            print(name, model, {"f1": row["macro_f1"], "mae": row["mae_count_total"],
                                "false_positive_scenes": row["negative_images_with_false_positives"]}, flush=True)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("x") as stream:
        json.dump(report, stream, indent=2)
        stream.write("\n")


if __name__ == "__main__":
    main()
