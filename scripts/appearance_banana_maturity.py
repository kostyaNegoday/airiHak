"""Frozen-feature, BananaID-only four-stage banana maturity experiment.

Reads two Hugging Face parquet exports; split BananaID deterministically by exact image
SHA256 within each class, train fixed alpha=1 multiclass ridge heads, freeze, then score
raw (non-augmented) BananaImageBD. Overripe means the dataset's ripeness class only;
rotten/spoiled labels and food-safety claims are not part of this experiment.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
from PIL import Image

CLASSES = ("green", "half-ripe", "ripe", "overripe")
BANANAID = {0: "half-ripe", 1: "overripe", 2: "ripe", 3: "green"}
EXTERNAL = {0: "green", 1: "overripe", 2: "ripe", 3: "half-ripe"}
TRAIN_PARQUET = (
    "https://huggingface.co/datasets/InriaXagriscienceFM/bananaid_classification/"
    "resolve/19c13248aca96e9000f7357ec64bc17a22815f9e/data/train-00000-of-00001.parquet"
)
TEST_PARQUET = (
    "https://huggingface.co/datasets/Project-AgML/BananaImageBD_ripeness_classification/"
    "resolve/1d10118219d0366851c26e35787e21a31a59fbdb/raw/train-00000-of-00001.parquet"
)


def read_rows(path, labelmap):
    import pyarrow.parquet as pq

    table = pq.read_table(path, columns=["image", "label"])
    rows = []
    for row in table.to_pylist():
        payload = row["image"]["bytes"]
        if not payload:
            raise ValueError(f"Missing embedded image in {path}")
        label = labelmap[row["label"]]
        rows.append((payload, label, hashlib.sha256(payload).hexdigest()))
    print(f"{path}: {len(rows)} images", flush=True)
    return rows


def confusion_metrics(confusion):
    results = {}
    for i, stage in enumerate(CLASSES):
        correct = int(confusion[i, i])
        support = int(confusion[i].sum())
        predicted = int(confusion[:, i].sum())
        results[stage] = {
            "precision": correct / predicted if predicted else 0.0,
            "recall": correct / support if support else 0.0,
            "f1": 2 * correct / (support + predicted) if support + predicted else 0.0,
            "support": support,
        }
    return {
        "per_class": results,
        "macro_f1": sum(row["f1"] for row in results.values()) / len(CLASSES),
    }


def conflicting_images(rows):
    labels_by_image = defaultdict(set)
    for _, label, digest in rows:
        labels_by_image[digest].add(label)
    return {digest: sorted(labels) for digest, labels in labels_by_image.items() if len(labels) > 1}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "--data-dir", type=Path, default=Path("var/datasets/banana-maturity")
    )
    ap.add_argument("--seed", type=int, default=314159)
    ap.add_argument("--batch-size", type=int, default=32)
    args = ap.parse_args()
    import torch
    import torch.nn.functional as F
    from torchvision.models import MobileNet_V3_Small_Weights, mobilenet_v3_small

    torch.set_num_threads(2)
    weights = MobileNet_V3_Small_Weights.IMAGENET1K_V1
    model = mobilenet_v3_small(weights=weights).cpu().eval()
    preprocess = weights.transforms()

    def embed(rows):
        out = []
        with torch.inference_mode():
            for i in range(0, len(rows), args.batch_size):
                ts = []
                for b, _, _ in rows[i : i + args.batch_size]:
                    with Image.open(io.BytesIO(b)) as im:
                        ts.append(preprocess(im.convert("RGB")))
                out.extend(
                    F.adaptive_avg_pool2d(model.features(torch.stack(ts)), 1)
                    .flatten(1)
                    .numpy()
                    .astype("float32")
                )
        return np.asarray(out, dtype=np.float64)

    train_path = args.data_dir / "bananaid.parquet"
    test_path = args.data_dir / "bananaimagebd-raw.parquet"
    train_rows = read_rows(train_path, BANANAID)
    ext_rows = read_rows(test_path, EXTERNAL)
    # Dataset-level integrity: counts, dimensions, and duplicates.
    src_counts = Counter(y for _, y, _ in train_rows)
    ext_counts = Counter(y for _, y, _ in ext_rows)
    # Exact content dedupe is the group boundary; deterministic hash selection within each label.
    train_ids = []
    internal_ids = []
    for label in CLASSES:
        by_hash = {}
        for i, r in enumerate(train_rows):
            if r[1] == label:
                by_hash.setdefault(r[2], []).append(i)
        groups = sorted(
            by_hash.values(),
            key=lambda g: hashlib.sha256(
                (str(args.seed) + train_rows[g[0]][2]).encode()
            ).hexdigest(),
        )
        ntest = max(1, round(0.20 * len(groups)))
        hold = {i for g in groups[:ntest] for i in g}
        internal_ids.extend(sorted(hold))
        train_ids.extend(i for g in groups[ntest:] for i in g)
    # Keep external images that do not exactly duplicate any BananaID image.
    src_sha = {r[2] for r in train_rows}
    if conflicting_images(train_rows):
        raise ValueError("BananaID contains identical image bytes with conflicting maturity labels")
    ext_conflicts = conflicting_images(ext_rows)
    ext_keep = [i for i, r in enumerate(ext_rows) if r[2] not in src_sha and r[2] not in ext_conflicts]
    internal_ids = np.asarray(internal_ids, dtype=int)
    train_ids = np.asarray(train_ids, dtype=int)
    X = embed(train_rows)
    E = embed(ext_rows)
    tx = X[train_ids]
    ty = np.asarray([CLASSES.index(train_rows[i][1]) for i in train_ids])
    mean = tx.mean(0)
    scale = np.maximum(tx.std(0), 1e-6)
    z = (tx - mean) / scale
    z /= np.maximum(np.linalg.norm(z, axis=1, keepdims=True), 1e-12)
    Y = np.full((len(ty), len(CLASSES)), -1.0, dtype=np.float64)
    Y[np.arange(len(ty)), ty] = 1.0
    W = np.linalg.solve(z.T @ z + np.eye(z.shape[1]), z.T @ Y)

    def score(ids, matrix, source):
        if not len(ids):
            return None
        xx = (matrix[ids] - mean) / scale
        xx /= np.maximum(np.linalg.norm(xx, axis=1, keepdims=True), 1e-12)
        pred = (xx @ W).argmax(1)
        truth = np.asarray([CLASSES.index(source[i][1]) for i in ids])
        cm = np.zeros((4, 4), int)
        for a, b in zip(truth, pred):
            cm[a, b] += 1
        recalls = []
        for k in range(4):
            recalls.append(float(cm[k, k] / cm[k].sum()) if cm[k].sum() else None)
        return {
            "n": len(ids),
            "accuracy": float(np.mean(pred == truth)),
            "macro_recall": float(np.mean([x for x in recalls if x is not None])),
            "confusion_true_rows_predicted_columns": cm.tolist(),
            "per_class_recall": dict(zip(CLASSES, recalls)),
            "counts": dict(Counter(source[i][1] for i in ids)),
            **confusion_metrics(cm),
        }

    report = {
        "source_training": {
            "name": "InriaXagriscienceFM/bananaid_classification",
            "revision": "h6n5srjjyw.1",
            "license": "CC BY 4.0",
            "parquet_url": TRAIN_PARQUET,
            "parquet_sha256": hashlib.sha256(train_path.read_bytes()).hexdigest(),
            "rows": len(train_rows),
            "label_counts": dict(src_counts),
        },
        "external_test": {
            "name": "Project-AgML/BananaImageBD_ripeness_classification raw config (BananaImageBD v2, DOI 10.17632/ptfscwtnyz.2)",
            "license": "CC BY 4.0",
            "parquet_url": TEST_PARQUET,
            "parquet_sha256": hashlib.sha256(test_path.read_bytes()).hexdigest(),
            "rows": len(ext_rows),
            "label_counts": dict(ext_counts),
        },
        "label_mapping": {
            "BananaID Unripe": "green",
            "BananaID Half_Ripe": "half-ripe",
            "BananaImageBD Semi-ripe": "half-ripe",
            "Ripe": "ripe",
            "Overripe": "overripe",
        },
        "procedure": "Frozen torchvision MobileNetV3-small IMAGENET1K_V1 global pooled 576-d features; train-only standardization and L2 normalization; per-class alpha=1 linear ridge; no fine-tuning, augmentation, external tuning, or test-guided changes. BananaID deterministic within-class SHA256-hash split (~80/20).",
        "split": {
            "seed": args.seed,
            "train_counts": dict(Counter(train_rows[i][1] for i in train_ids)),
            "internal_holdout_counts": dict(
                Counter(train_rows[i][1] for i in internal_ids)
            ),
            "external_exact_sha_duplicates_dropped": sum(digest in src_sha for _, _, digest in ext_rows),
            "external_conflicting_images": ext_conflicts,
            "external_conflicting_rows_dropped": sum(digest in ext_conflicts for _, _, digest in ext_rows),
            "external_rows_scored": len(ext_keep),
        },
        "internal_holdout": score(internal_ids, X, train_rows),
        "independent_external": score(np.asarray(ext_keep, dtype=int), E, ext_rows),
        "limitations": [
            "Only dataset labels and dataset-level class semantics; no manual verification of maturity stage.",
            "Overripe is a maturity stage label, not a spoiled/rotten label or a safety assessment.",
            "External images are independent dataset/domain, but possible cross-dataset near duplicates were not comprehensively detected yet.",
            "No confidence calibration; one collection setting may not represent consumer images.",
        ],
    }
    args.data_dir.mkdir(parents=True, exist_ok=True)
    out = args.data_dir / "evaluation.json"
    out.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n")
    np.savez_compressed(
        args.data_dir / "linear-ridge-head.npz",
        mean=mean,
        scale=scale,
        weights=W,
        classes=np.asarray(CLASSES),
    )
    print(
        json.dumps(
            {
                "report": str(out),
                "source_counts": dict(src_counts),
                "external_counts": dict(ext_counts),
                "internal": report["internal_holdout"],
                "external": report["independent_external"],
            },
            indent=2,
        ),
        flush=True,
    )


if __name__ == "__main__":
    main()
