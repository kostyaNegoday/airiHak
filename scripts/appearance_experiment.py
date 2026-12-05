"""Train/evaluate a CPU HSV+HOG baseline on provider train/test folders."""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

import numpy as np
from PIL import Image
from sklearn.metrics import accuracy_score, confusion_matrix, f1_score, precision_recall_fscore_support
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVC

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ml.appearance import AppearanceModel, image_features

FRUITS = ("apple", "banana", "orange")
STATES = ("fresh", "rotten")


def dhash(path: Path) -> int:
    with Image.open(path) as im:
        a = np.asarray(im.convert("L").resize((9, 8), Image.Resampling.BILINEAR))
    return sum(int(a[y, x] > a[y, x + 1]) << (y * 8 + x) for y in range(8) for x in range(8))


def record_hashes(paths: list[Path]):
    rows = []
    for path in paths:
        data = path.read_bytes()
        rows.append((path, hashlib.sha256(data).hexdigest(), dhash(path)))
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("var/datasets/appearance/subset"))
    parser.add_argument("--out", type=Path, default=Path("var/artifacts/appearance"))
    args = parser.parse_args()
    manifest_path = args.data / "manifest.json"
    if not manifest_path.is_file():
        raise SystemExit(f"Missing {manifest_path}; run scripts/appearance_fetch.py first")
    source_manifest = json.loads(manifest_path.read_text())
    file_index = json.loads(Path("var/datasets/appearance/kaggle-files-v2.json").read_text())
    source_pool_counts = Counter()
    source_folder_map = {"apple": "apple", "banana": "banana", "orange": "orange",
                         "rottenapple": "rottenapples", "rottenbanana": "rottenbanana",
                         "rottenorange": "rottenoranges"}
    for row in file_index:
        parts = row.get("name", "").split("/")
        if len(parts) == 3 and parts[0] in ("train", "test"):
            state = "rotten" if parts[1].startswith("rotten") else "fresh"
            fruit = next((f for f, folder in (("apple", "apple"), ("banana", "banana"), ("orange", "orange"))
                          if parts[1] == folder or parts[1] == "rotten" + folder + ("s" if folder != "banana" else "")), None)
            if fruit:
                source_pool_counts[f"{parts[0]}/{fruit}/{state}"] += 1
    models = {}
    report = {"source": source_manifest["source"], "version": source_manifest["version"],
              "license": source_manifest["license"], "provider_split": "train/test",
              "method": "HSV histogram (8x4x4) + HOG (8x8 cells, 9 bins), StandardScaler + RBF SVC",
              "seed": source_manifest["seed"],
              "selection": "24 deterministic hash-ranked images per provider train/test × fruit × state folder; metrics use only the selected source-test subset",
              "source_pool_counts": dict(source_pool_counts), "duplicate_audit": {}, "per_fruit": {},
              "limits": ["Fresh/rotten only; no maturity stages, pears, cut state, or safety prediction.",
                         "SVC signed margins are uncalibrated; no confidence is emitted."]}

    for fruit in FRUITS:
        train_paths = {state: sorted((args.data / "train" / fruit / state).glob("*")) for state in STATES}
        test_paths = {state: sorted((args.data / "test" / fruit / state).glob("*")) for state in STATES}
        if not all(train_paths.values()) or not all(test_paths.values()):
            raise SystemExit(f"Incomplete folders for {fruit}; rerun fetcher")

        train_records = [r for state in STATES for r in record_hashes(train_paths[state])]
        test_records = [r for state in STATES for r in record_hashes(test_paths[state])]
        train_sha = {sha for _, sha, _ in train_records}
        train_dhash = [h for _, _, h in train_records]
        duplicate_test = []
        duplicate_details = []
        for path, sha, h in test_records:
            exact = sha in train_sha
            distances = [(h ^ other).bit_count() for other in train_dhash]
            near = min(distances, default=64) <= 1
            if exact or near:
                duplicate_test.append(path)
                duplicate_details.append({"path": str(path), "exact_sha256_match": exact,
                                          "minimum_dhash_distance": min(distances, default=None)})
        report["duplicate_audit"][fruit] = {
            "train_images": len(train_records), "provider_test_images": len(test_records),
            "exact_or_dhash_le_1_test_duplicates_excluded": len(duplicate_test),
            "excluded_items": duplicate_details,
            "policy": "test item excluded if exact SHA-256 or 64-bit dHash distance <= 1 from any train item",
        }

        train_x, train_y = [], []
        for state in STATES:
            for path in train_paths[state]:
                train_x.append(image_features(path))
                train_y.append(state)
        test_x, test_y, kept_paths = [], [], []
        for state in STATES:
            for path in test_paths[state]:
                if path in duplicate_test:
                    continue
                test_x.append(image_features(path))
                test_y.append(state)
                kept_paths.append(path)
        if len(set(test_y)) != 2:
            raise SystemExit(f"Too few nonduplicate test items for {fruit}")

        model = make_pipeline(StandardScaler(), SVC(C=1.0, kernel="rbf", class_weight="balanced"))
        model.fit(np.stack(train_x), np.asarray(train_y))
        predicted = model.predict(np.stack(test_x))
        labels = list(STATES)
        prec, rec, f1, support = precision_recall_fscore_support(test_y, predicted, labels=labels, zero_division=0)
        models[fruit] = model
        report["per_fruit"][fruit] = {
            "selected_train_counts": dict(Counter(train_y)),
            "selected_provider_test_counts": dict(Counter([state for state in STATES for _ in test_paths[state]])),
            "evaluated_test_counts": dict(Counter(test_y)),
            "accuracy": float(accuracy_score(test_y, predicted)),
            "macro_f1": float(f1_score(test_y, predicted, labels=labels, average="macro", zero_division=0)),
            "confusion_matrix_true_rows_predicted_columns_fresh_rotten": confusion_matrix(test_y, predicted, labels=labels).tolist(),
            "per_class": {label: {"precision": float(prec[i]), "recall": float(rec[i]),
                                   "f1": float(f1[i]), "support": int(support[i])}
                           for i, label in enumerate(labels)},
        }

    args.out.mkdir(parents=True, exist_ok=True)
    import joblib
    model_path = args.out / "appearance-hsv-hog-svc.joblib"
    joblib.dump(AppearanceModel(models), model_path)
    portable = {"schema_version": 1,
                "description": "CPU binary visual freshness SVC; positive margin means rotten; margin is uncalibrated",
                "feature": {"name": "HSV histogram + HOG", "dimension": 704,
                            "histogram_bins": [8, 4, 4], "hog_cells": [8, 8], "hog_bins": 9,
                            "input_pixels": [96, 96]}, "models": {}}
    for fruit, pipeline in models.items():
        scaler, svc = pipeline.named_steps["standardscaler"], pipeline.named_steps["svc"]
        portable["models"][fruit] = {
            "classes": [str(c) for c in svc.classes_],
            "positive_margin_class": "rotten",
            "scaler_mean": scaler.mean_.tolist(), "scaler_scale": scaler.scale_.tolist(),
            "support_vectors": svc.support_vectors_.tolist(),
            "dual_coef": svc.dual_coef_[0].tolist(),
            "intercept": float(svc.intercept_[0]), "gamma": float(svc._gamma),
        }
    portable_path = args.out / "appearance-svc-parameters.json"
    portable_path.write_text(json.dumps(portable, separators=(",", ":")) + "\n")
    report["checkpoint"] = str(model_path)
    report["portable_parameters"] = str(portable_path)
    (args.out / "appearance-report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n")
    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
