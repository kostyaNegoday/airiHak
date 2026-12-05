"""Verify the local frozen Commons test against tracked image hashes and annotations."""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps

from scripts.evaluate_detector import ground_truth

ROOT = Path(__file__).resolve().parents[2]


def verify(root, manifest_path):
    rows = json.loads(manifest_path.read_text())["images"]
    expected_files = {row["filename"] for row in rows}
    if {path.name for path in (root / "images").glob("*.jpg")} != expected_files:
        raise ValueError(f"Unexpected image inventory in {root}")
    for row in rows:
        filename = row["filename"]
        image = root / "images" / filename
        if hashlib.sha256(image.read_bytes()).hexdigest() != row["sha256"]:
            raise ValueError(f"Image content changed for {filename}")
        with Image.open(image) as photo:
            size = ImageOps.exif_transpose(photo).size
        if size != (row["width"], row["height"]):
            raise ValueError(f"Image dimensions changed for {filename}")
        label = root / "labels" / (image.stem + ".txt")
        actual = ground_truth(label, size)
        expected = row.get("boxes", [])
        if len(actual) != len(expected):
            raise ValueError(f"Annotation count changed for {filename}")
        for (class_id, rectangle), box in zip(actual, expected):
            x, y, width, height = box["yolo_xywh"]
            expected_rectangle = np.clip(
                [x - width / 2, y - height / 2, x + width / 2, y + height / 2], 0, 1
            )
            expected_rectangle *= [size[0], size[1], size[0], size[1]]
            if class_id != box["class_id"] or not np.allclose(
                rectangle, expected_rectangle, atol=1e-5
            ):
                raise ValueError(f"Annotation changed for {filename}")
    return len(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--dataset", type=Path, default=ROOT / "var/datasets/positive-field-test"
    )
    args = parser.parse_args()
    reports = ROOT / "ml/reports"
    positive = verify(args.dataset, reports / "blind-field-positive-sources.json")
    negative = verify(
        args.dataset / "negative", reports / "blind-field-negative-sources.json"
    )
    print(f"Verified {positive} positive and {negative} negative images")


if __name__ == "__main__":
    main()
