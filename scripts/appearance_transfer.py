"""Frozen ImageNet MobileNetV3-small features + fixed CPU ridge baselines."""
from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path

import numpy as np
from PIL import Image

FRUITS = ("apple", "banana", "orange")
STATES = ("fresh", "rotten")


def dhash(path: Path) -> int:
    with Image.open(path) as im:
        a = np.asarray(im.convert("L").resize((9, 8), Image.Resampling.BILINEAR))
    return sum(int(a[y, x] > a[y, x + 1]) << (y * 8 + x)
               for y in range(8) for x in range(8))


def hashes(paths: list[Path]):
    return [(path, hashlib.sha256(path.read_bytes()).hexdigest(), dhash(path)) for path in paths]


def extract(paths: list[Path], batch_size: int, weights_cache: Path | None) -> np.ndarray:
    import torch
    import torch.nn.functional as F
    from torchvision.models import MobileNet_V3_Small_Weights, mobilenet_v3_small

    torch.set_num_threads(2)
    torch.manual_seed(1927)
    weights = MobileNet_V3_Small_Weights.IMAGENET1K_V1
    if weights_cache is not None:
        torch.hub.set_dir(str(weights_cache))
    model = mobilenet_v3_small(weights=weights).cpu().eval()
    preprocess = weights.transforms()
    features = []
    with torch.inference_mode():
        for start in range(0, len(paths), batch_size):
            tensors = []
            for path in paths[start:start + batch_size]:
                with Image.open(path) as image:
                    tensors.append(preprocess(image.convert("RGB")))
            batch = torch.stack(tensors).cpu()
            embedding = F.adaptive_avg_pool2d(model.features(batch), 1).flatten(1)
            features.append(embedding.cpu().numpy().astype(np.float32))
    return np.concatenate(features, axis=0)


def metrics(y_true: list[str], scores: np.ndarray) -> dict:
    predicted = ["rotten" if score >= 0 else "fresh" for score in scores]
    rows = {}
    f1s = []
    for label in STATES:
        tp = sum(actual == label and pred == label for actual, pred in zip(y_true, predicted))
        fp = sum(actual != label and pred == label for actual, pred in zip(y_true, predicted))
        fn = sum(actual == label and pred != label for actual, pred in zip(y_true, predicted))
        precision = tp / (tp + fp) if tp + fp else 0.0
        recall = tp / (tp + fn) if tp + fn else 0.0
        f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
        rows[label] = {"precision": precision, "recall": recall, "f1": f1,
                       "support": sum(actual == label for actual in y_true)}
        f1s.append(f1)
    return {"accuracy": sum(a == p for a, p in zip(y_true, predicted)) / len(y_true),
            "macro_f1": sum(f1s) / len(f1s), "per_class": rows,
            "confusion_matrix_true_rows_predicted_columns_fresh_rotten": [
                [sum(a == "fresh" and p == "fresh" for a, p in zip(y_true, predicted)),
                 sum(a == "fresh" and p == "rotten" for a, p in zip(y_true, predicted))],
                [sum(a == "rotten" and p == "fresh" for a, p in zip(y_true, predicted)),
                 sum(a == "rotten" and p == "rotten" for a, p in zip(y_true, predicted))]]}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("var/datasets/appearance/subset"))
    parser.add_argument("--out", type=Path, default=Path("var/artifacts/appearance"))
    parser.add_argument("--batch-size", type=int, default=16)
    parser.add_argument("--weights-cache", type=Path)
    args = parser.parse_args()
    source_manifest = json.loads((args.data / "manifest.json").read_text())
    baseline_path = args.out / "appearance-report.json"
    baseline = json.loads(baseline_path.read_text())

    paths = []
    labels = []
    split_names = []
    fruits = []
    for split in ("train", "test"):
        for fruit in FRUITS:
            for state in STATES:
                folder = args.data / split / fruit / state
                for path in sorted(folder.glob("*")):
                    paths.append(path)
                    labels.append(state)
                    split_names.append(split)
                    fruits.append(fruit)
    embedding_path = args.out / "appearance-mobilenetv3-small-features.npz"
    if embedding_path.is_file():
        cached = np.load(embedding_path, allow_pickle=False)
        if cached["paths"].tolist() == [str(path) for path in paths]:
            all_x = cached["features"]
        else:
            all_x = extract(paths, args.batch_size, args.weights_cache)
            np.savez_compressed(embedding_path, paths=np.asarray([str(p) for p in paths]), features=all_x)
    else:
        all_x = extract(paths, args.batch_size, args.weights_cache)
        args.out.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(embedding_path, paths=np.asarray([str(p) for p in paths]), features=all_x)

    report = {"source": source_manifest["source"], "version": source_manifest["version"],
              "license": source_manifest["license"], "provider_split": "train/test",
              "feature_extractor": "torchvision MobileNetV3-small IMAGENET1K_V1, frozen, CPU, global-average pooled 576-d embeddings",
              "training": "No fine-tuning. Per-fruit ridge classifiers; fixed alpha=1.0; fixed RBF gamma=1/d after L2 normalization. No test tuning.",
              "seed": source_manifest["seed"], "selection": baseline["selection"],
              "duplicate_audit": {}, "per_fruit": {}, "baseline_comparison": {},
              "limits": ["Fresh/rotten only; no maturity stages, pears, cut state, or food-safety prediction.",
                         "Scores are uncalibrated margins; no confidence is emitted."]}
    X = all_x.astype(np.float64)
    split_names = np.asarray(split_names)
    fruits = np.asarray(fruits)
    labels_array = np.asarray(labels)

    for fruit in FRUITS:
        train_idx = np.where((split_names == "train") & (fruits == fruit))[0]
        test_idx = np.where((split_names == "test") & (fruits == fruit))[0]
        train_hash = hashes([paths[i] for i in train_idx])
        test_hash = hashes([paths[i] for i in test_idx])
        sha_train = {sha for _, sha, _ in train_hash}
        dhash_train = [h for _, _, h in train_hash]
        dup_paths = set()
        excluded = []
        for path, sha, h in test_hash:
            exact = sha in sha_train
            distances = [(h ^ other).bit_count() for other in dhash_train]
            near = min(distances, default=64) <= 1
            if exact or near:
                dup_paths.add(path)
                excluded.append({"path": str(path), "exact_sha256_match": exact,
                                 "minimum_dhash_distance": min(distances, default=None)})
        keep = np.asarray([i for i in test_idx if paths[int(i)] not in dup_paths], dtype=np.int64)
        report["duplicate_audit"][fruit] = {
            "train_images": len(train_idx), "provider_test_images": len(test_idx),
            "exact_or_dhash_le_1_test_duplicates_excluded": len(dup_paths),
            "excluded_items": excluded,
            "policy": "test item excluded if exact SHA-256 or 64-bit dHash distance <= 1 from any train item",
        }

        train_y = labels_array[train_idx]
        y = np.where(train_y == "rotten", 1.0, -1.0)
        train_x = X[train_idx]
        # Standardize from training data only, then L2-normalize each embedding.
        mean = train_x.mean(axis=0)
        scale = np.maximum(train_x.std(axis=0), 1e-6)
        ztrain = (train_x - mean) / scale
        ztest = (X[keep] - mean) / scale
        ztrain /= np.maximum(np.linalg.norm(ztrain, axis=1, keepdims=True), 1e-12)
        ztest /= np.maximum(np.linalg.norm(ztest, axis=1, keepdims=True), 1e-12)
        ytest = labels_array[keep].tolist()

        # Fixed-alpha primal ridge regression.
        linear_w = np.linalg.solve(ztrain.T @ ztrain + np.eye(ztrain.shape[1]), ztrain.T @ y)
        linear_scores = ztest @ linear_w
        # Fixed gamma=1/d and alpha=1 kernel ridge regression in the RBF space.
        gamma = 1.0 / ztrain.shape[1]
        dtrain = np.maximum(np.sum(ztrain * ztrain, axis=1)[:, None] +
                             np.sum(ztrain * ztrain, axis=1)[None, :] - 2 * ztrain @ ztrain.T, 0)
        ktrain = np.exp(-gamma * dtrain)
        alpha = np.linalg.solve(ktrain + np.eye(ktrain.shape[0]), y)
        dtest = np.maximum(np.sum(ztest * ztest, axis=1)[:, None] +
                            np.sum(ztrain * ztrain, axis=1)[None, :] - 2 * ztest @ ztrain.T, 0)
        ktest = np.exp(-gamma * dtest)
        rbf_scores = ktest @ alpha

        report["per_fruit"][fruit] = {
            "selected_train_counts": dict(Counter(train_y.tolist())),
            "selected_provider_test_counts": dict(Counter(labels_array[test_idx].tolist())),
            "evaluated_test_counts": dict(Counter(ytest)),
            "linear_ridge": metrics(ytest, linear_scores),
            "rbf_kernel_ridge": metrics(ytest, rbf_scores),
        }
        previous = baseline["per_fruit"][fruit]
        report["baseline_comparison"][fruit] = {
            "previous_hsv_hog_accuracy": previous["accuracy"],
            "previous_hsv_hog_macro_f1": previous["macro_f1"],
            "linear_ridge_accuracy_delta": report["per_fruit"][fruit]["linear_ridge"]["accuracy"] - previous["accuracy"],
            "linear_ridge_macro_f1_delta": report["per_fruit"][fruit]["linear_ridge"]["macro_f1"] - previous["macro_f1"],
            "rbf_kernel_ridge_accuracy_delta": report["per_fruit"][fruit]["rbf_kernel_ridge"]["accuracy"] - previous["accuracy"],
            "rbf_kernel_ridge_macro_f1_delta": report["per_fruit"][fruit]["rbf_kernel_ridge"]["macro_f1"] - previous["macro_f1"],
        }
    report_path = args.out / "appearance-transfer-report.json"
    report_path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n")
    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
