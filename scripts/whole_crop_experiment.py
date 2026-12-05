"""Research a whole-fruit veto from positive and hard-negative crops; never modifies live inference."""
import argparse
import hashlib
import json
import random
from collections import defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image, ImageOps

from ml.detector import Detector
from scripts.appearance_transfer import extract
from scripts.evaluate_detector import calculate, ground_truth

MIME_EXTENSIONS = {".jpg", ".jpeg", ".png"}


def images(root):
    return sorted(path for path in root.rglob("*") if path.suffix.lower() in MIME_EXTENSIONS and path.is_file())


def open_photo(path):
    with Image.open(path) as raw:
        return ImageOps.exif_transpose(raw).convert("RGB")


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def make_crops(paths, directory, detector=None, labels=None):
    rows = []
    for path in paths:
        photo = open_photo(path)
        if labels is not None:
            boxes = [list(box) for _, box in ground_truth(labels / (path.stem + ".txt"), photo.size)]
        else:
            predictions, _ = detector.predict(photo)
            boxes = [row["bbox_xyxy"] for row in predictions[:4]]
            if not boxes:
                boxes = [[0, 0, photo.width, photo.height]]
        rows.extend(save_crops(path, photo, boxes, directory))
    return rows


def save_crops(source, photo, boxes, directory):
    paths = []
    for index, box in enumerate(boxes):
        crop = photo.crop(tuple(round(float(value)) for value in box))
        if min(crop.width, crop.height) < 12:
            continue
        path = directory / f"{source.stem}_{index}.png"
        crop.save(path)
        paths.append(path)
    return paths


def fit_ridge(positive, negative):
    raw = np.concatenate((positive, negative)).astype(np.float64)
    mean, scale = raw.mean(axis=0), np.maximum(raw.std(axis=0), 1e-6)
    train = (raw - mean) / scale
    train /= np.maximum(np.linalg.norm(train, axis=1, keepdims=True), 1e-12)
    target = np.concatenate((np.ones(len(positive)), -np.ones(len(negative))))
    weights = np.concatenate((np.full(len(positive), 0.5 / len(positive)),
                              np.full(len(negative), 0.5 / len(negative))))
    weighted = train * np.sqrt(weights[:, None])
    coefficients = np.linalg.solve(weighted.T @ weighted + np.eye(train.shape[1]) * 0.005,
                                   weighted.T @ (target * np.sqrt(weights)))
    return mean, scale, coefficients


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("positive-train", "negative-train", "positive-test", "negative-test", "out"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--weights", type=Path, default=Path("var/artifacts/models/fruit-detector.pt"))
    parser.add_argument("--config", type=Path, default=Path("ml/fruit-detector-v1.json"))
    parser.add_argument("--include-positive-prefix", action="append", default=[],
                        help="Include every annotated training photo with this filename prefix")
    args = parser.parse_args()
    positive_root, positive_labels = args.positive_train/"images/train", args.positive_train/"labels/train"
    positive_test, positive_test_labels = args.positive_test/"images", args.positive_test/"labels"
    negative_train = images(args.negative_train)
    negative_test = images(args.negative_test)
    positive_test_paths = images(positive_test)
    train_positive = defaultdict(list)
    for path in images(positive_root):
        annotation = positive_labels/(path.stem+".txt")
        if annotation.is_file():
            classes = {int(row.split()[0]) for row in annotation.read_text().splitlines() if row.strip()}
            for category in classes:
                train_positive[category].append(path)
    rng = random.Random(545)
    chosen = {path for group in train_positive.values() for path in rng.sample(group, min(28, len(group)))}
    if args.include_positive_prefix:
        chosen.update(path for group in train_positive.values() for path in group
                      if path.name.startswith(tuple(args.include_positive_prefix)))
    chosen = sorted(chosen)
    if not chosen or not negative_train or not positive_test_paths or not negative_test:
        parser.error("All four data partitions must contain images")
    if set(map(digest, chosen+negative_train)).intersection(map(digest, positive_test_paths+negative_test)):
        parser.error("Identical image found in train and test")

    detector = Detector(args.weights, args.config, "cpu")
    operating = detector.config.confidence_threshold
    detector.config.confidence_threshold = min(operating, .15)
    with TemporaryDirectory() as temp:
        folder = Path(temp)
        for sub in ("positive","negative","test"):
            (folder/sub).mkdir()
        true_crops = make_crops(chosen, folder/"positive", labels=positive_labels)
        false_crops = make_crops(negative_train, folder/"negative", detector=detector)
        if not true_crops or not false_crops:
            raise ValueError("Missing crops for one class")
        # Extract both categories in one pass so they use the same frozen backbone.
        vectors = extract(true_crops+false_crops, 24, None)
        mean, scale, coefficients = fit_ridge(vectors[:len(true_crops)], vectors[len(true_crops):])
        detector.config.confidence_threshold = operating
        reports, path_list, crop_index = [], [], []
        for path in positive_test_paths+negative_test:
            photo = open_photo(path)
            labels = (positive_test_labels/(path.stem+".txt"))
            targets = ground_truth(labels, photo.size) if path in positive_test_paths else []
            boxes, _ = detector.predict(photo)
            reports.append((path.name, boxes, targets))
            for idx, row in enumerate(boxes):
                saved = save_crops(Path(f"{path.stem}_{idx}"), photo, [row["bbox_xyxy"]], folder/"test")
                if saved:
                    path_list.extend(saved)
                    crop_index.append((len(reports)-1, idx))
        scores = {}
        if path_list:
            test = (extract(path_list,24,None) - mean) / scale
            test /= np.maximum(np.linalg.norm(test,axis=1,keepdims=True),1e-12)
            scores = dict(zip(crop_index,(test @ coefficients).tolist()))
        raw = [(pred,gt) for _,pred,gt in reports]
        filtered = [([row for n,row in enumerate(pred) if scores.get((i,n), 0) >= 0],gt)
                    for i,(_,pred,gt) in enumerate(reports)]
        result = {
            "experimental": True, "method": "frozen MobileNetV3-small, balanced ridge, fixed signed threshold 0",
            "whole_crop_train": len(true_crops), "hard_negative_crop_train": len(false_crops),
            "whole_image_test": len(positive_test_paths), "hard_negative_image_test": len(negative_test),
            "baseline": calculate(raw,operating,False), "veto": calculate(filtered,operating,False),
            "cases": [{"image":name,"ground_truth":len(gt),"baseline":len(pred),"veto":len(filtered[i][0])}
                      for i,(name,pred,gt) in enumerate(reports)],
        }
    args.out.parent.mkdir(parents=True,exist_ok=True)
    args.out.write_text(json.dumps(result,indent=2)+"\n")
    for mode in ("baseline","veto"):
        print(mode, {key:result[mode][key] for key in ("macro_f1","negative_images_with_false_positives","mae_count_total")})


if __name__ == "__main__":
    main()
