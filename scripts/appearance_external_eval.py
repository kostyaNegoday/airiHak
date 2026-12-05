"""Evaluate the frozen appearance classifier on reviewed, independent Commons photos."""

import argparse
import csv
import hashlib
import json
import math
from pathlib import Path

import numpy as np
from PIL import Image

from scripts.appearance_transfer import FRUITS, dhash, extract, metrics


def image_hashes(path):
    with Image.open(path) as image:
        pixels = np.asarray(image.convert("L").resize((32, 32), Image.Resampling.BILINEAR), dtype=np.float64)
    frequency = np.arange(32)[:, None]
    position = np.arange(32)[None, :]
    dct = np.cos(np.pi * (2 * position + 1) * frequency / 64) / 4
    dct[0] /= math.sqrt(2)
    low = (dct @ pixels @ dct.T)[:8, :8]
    midpoint = np.median(low[1:, :])
    phash = sum(int(value > midpoint) << index for index, value in enumerate(low.flat))
    return hashlib.sha256(path.read_bytes()).hexdigest(), dhash(path), phash


def normalized(features, mean, scale):
    features = (features - mean) / scale
    return features / np.maximum(np.linalg.norm(features, axis=1, keepdims=True), 1e-12)


def wilson(correct, count):
    if not count:
        return None
    z = 1.959963984540054
    ratio = correct / count
    denominator = 1 + z * z / count
    center = (ratio + z * z / (2 * count)) / denominator
    radius = z * math.sqrt(ratio * (1 - ratio) / count + z * z / (4 * count**2)) / denominator
    return [max(0, center - radius), min(1, center + radius)]


def fit_heads(features, labels, archived):
    heads = {}
    reproduction = {}
    for fruit in FRUITS:
        train = [i for i, row in enumerate(labels) if row[:2] == ("train", fruit)]
        train_sha = {labels[i][3][0] for i in train}
        train_dhash = [labels[i][3][1] for i in train]
        test = [
            i for i, (split, species, _, (sha, dh, _)) in enumerate(labels)
            if (split, species) == ("test", fruit) and sha not in train_sha
            and all((dh ^ reference).bit_count() > 1 for reference in train_dhash)
        ]
        x = features[train]
        mean, scale = x.mean(axis=0), np.maximum(x.std(axis=0), 1e-6)
        z = normalized(x, mean, scale)
        targets = np.array([1.0 if labels[i][2] == "rotten" else -1.0 for i in train])
        weights = np.linalg.solve(z.T @ z + np.eye(z.shape[1]), z.T @ targets)
        observed = metrics([labels[i][2] for i in test], normalized(features[test], mean, scale) @ weights)
        expected = archived["per_fruit"][fruit]["linear_ridge"]["accuracy"]
        if not math.isclose(observed["accuracy"], expected, abs_tol=1e-10):
            raise ValueError(f"{fruit}: source metrics did not reproduce")
        reproduction[fruit] = {"n": len(test), "accuracy": observed["accuracy"]}
        heads[fruit] = (mean, scale, weights)
    return heads, reproduction


def summarize(rows):
    correct = sum(row["correct"] for row in rows)
    report = {"correct": correct, "support": len(rows), "accuracy_95_wilson": wilson(correct, len(rows))}
    if rows:
        report.update(metrics([row["gold_binary_mapping"] for row in rows],
                              np.array([row["score_margin_uncalibrated"] for row in rows])))
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("var/datasets/appearance-external"))
    parser.add_argument("--cache", type=Path, default=Path("var/artifacts/appearance/appearance-mobilenetv3-small-features.npz"))
    parser.add_argument("--source-report", type=Path, default=Path("var/artifacts/appearance/appearance-transfer-report.json"))
    args = parser.parse_args()
    manifest = json.loads((args.data / "manifest.json").read_text())
    rows = manifest["samples"]
    paths = [args.data / row["file"] for row in rows]
    external = extract(paths, 8, None).astype(np.float64)

    with np.load(args.cache, allow_pickle=False) as cache:
        source_paths = [Path(path) for path in cache["paths"].tolist()]
        features = cache["features"].astype(np.float64)
    labels = [(*path.parts[-4:-1], image_hashes(path)) for path in source_paths]
    heads, reproduction = fit_heads(features, labels, json.loads(args.source_report.read_text()))
    results = []
    for row, path, vector in zip(rows, paths, external, strict=True):
        sha, dh, ph = image_hashes(path)
        overlapping = [
            str(source) for source, (_, _, _, (source_sha, source_dh, source_ph)) in zip(source_paths, labels)
            if sha == source_sha or (dh ^ source_dh).bit_count() <= 1 or (ph ^ source_ph).bit_count() <= 4
        ]
        mean, scale, weights = heads[row["fruit"]]
        score = float((normalized(vector[None], mean, scale) @ weights).item())
        prediction = "rotten" if score >= 0 else "fresh"
        label = "rotten" if row["visual_label"] == "degraded" else "fresh"
        results.append({
            "file": row["file"], "fruit": row["fruit"], "visual_label": row["visual_label"],
            "gold_binary_mapping": label, "predicted_state": prediction, "score_margin_uncalibrated": score,
            "correct": prediction == label, "source_overlap": overlapping, "author": row["artist"],
            "license": row["license"], "source_page_url": row["source_page_url"], "image_sha256": sha,
            "reviewed_evidence": row["reviewed_evidence"],
        })
    eligible = [row for row in results if not row["source_overlap"]]
    report = {
        "model": "Frozen MobileNetV3-small IMAGENET1K_V1 + per-fruit ridge, alpha=1",
        "source_heldout_reproduction": reproduction,
        "external_source": "Wikimedia Commons",
        "duplicate_audit": {
            "source_images": len(source_paths), "external_images": len(rows), "excluded": len(rows) - len(eligible),
            "policy": "Exclude matching SHA-256, dHash distance ≤1, or pHash distance ≤4",
        },
        "per_fruit": {fruit: summarize([row for row in eligible if row["fruit"] == fruit]) for fruit in FRUITS},
        "overall": summarize(eligible),
        "limits": [
            "Small convenience sample of visibly intact or degraded fruit; photographer framing varies.",
            "Scores are uncalibrated. No evidence about maturity, internal quality, or edibility.",
        ],
        "predictions": results,
    }
    out = args.data / "evaluation"
    out.mkdir(parents=True, exist_ok=True)
    (out / "report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n")
    with (out / "predictions.csv").open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(results[0]))
        writer.writeheader()
        writer.writerows(results)
    print(json.dumps(report["overall"], indent=2))


if __name__ == "__main__":
    main()
