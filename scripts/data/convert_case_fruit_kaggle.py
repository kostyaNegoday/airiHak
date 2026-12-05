#!/usr/bin/env python3
"""Convert Kaggle mbkinaci fruit-images-for-object-detection VOC to YOLO.

Example:
  python3 scripts/data/convert_case_fruit_kaggle.py \
    var/datasets/case_fruit_kaggle/raw/fruit-images-for-object-detection.zip \
    var/datasets/case_fruit_kaggle/yolo

Kaggle's original train/test membership is retained as train/val respectively.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import shutil
import zipfile
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from xml.etree import ElementTree as ET

from PIL import Image

CLASSES = {"apple": 0, "banana": 1, "pear": 2, "orange": 3}
SOURCE = "https://www.kaggle.com/datasets/mbkinaci/fruit-images-for-object-detection"
LICENSE = "CC0: Public Domain (Kaggle dataset metadata)"


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("archive", type=Path)
    ap.add_argument("output", type=Path)
    args = ap.parse_args()
    archive, out = args.archive.resolve(), args.output.resolve()
    if out.exists():
        shutil.rmtree(out)
    extracted = out.parent / (out.name + "_voc")
    if extracted.exists():
        shutil.rmtree(extracted)
    extracted.mkdir(parents=True)
    with zipfile.ZipFile(archive) as z:
        for info in z.infolist():
            p = Path(info.filename)
            if p.is_absolute() or ".." in p.parts:
                raise ValueError(f"Unsafe archive path: {info.filename}")
            z.extract(info, extracted)

    out.mkdir(parents=True)
    (out / "manifest.csv").parent.mkdir(parents=True, exist_ok=True)
    records, split_counts = [], Counter()
    stamp = datetime.now(timezone.utc).isoformat()
    for source_split, split in (("train", "train"), ("test", "val")):
        folder = extracted / ("train_zip" if source_split == "train" else "test_zip") / source_split
        for image_path in sorted(folder.glob("*.jpg")):
            xml_path = image_path.with_suffix(".xml")
            root = ET.parse(xml_path).getroot()
            with Image.open(image_path) as im:
                im.verify()
            with Image.open(image_path) as im:
                width, height = im.size
            lines, counts = [], Counter()
            for obj in root.findall("object"):
                name = (obj.findtext("name") or "").strip().lower()
                if name not in CLASSES:
                    raise ValueError(f"Unknown class {name!r} in {xml_path}")
                box = obj.find("bndbox")
                if box is None:
                    raise ValueError(f"Missing bndbox in {xml_path}")
                # VOC coordinates use 1-based inclusive corners; convert to
                # zero-based pixel-edge coordinates before normalization.
                x1 = max(0., min(float(width), float(box.findtext("xmin")) - 1))
                y1 = max(0., min(float(height), float(box.findtext("ymin")) - 1))
                x2 = max(0., min(float(width), float(box.findtext("xmax"))))
                y2 = max(0., min(float(height), float(box.findtext("ymax"))))
                if x2 <= x1 or y2 <= y1:
                    raise ValueError(f"Invalid box {(x1,y1,x2,y2)} in {xml_path}")
                cx, cy = (x1 + x2) / (2 * width), (y1 + y2) / (2 * height)
                bw, bh = (x2 - x1) / width, (y2 - y1) / height
                lines.append(f"{CLASSES[name]} {cx:.8f} {cy:.8f} {bw:.8f} {bh:.8f}")
                counts[name] += 1
            stem = image_path.stem
            ip = Path("images") / split / image_path.name
            lp = Path("labels") / split / f"{stem}.txt"
            (out / ip).parent.mkdir(parents=True, exist_ok=True)
            (out / lp).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(image_path, out / ip)
            (out / lp).write_text("\n".join(lines) + ("\n" if lines else ""))
            group = f"mbkinaci:{source_split}:{stem}"
            records.append({
                "image_id": stem, "relative_path": ip.as_posix(), "label_path": lp.as_posix(),
                "split": split, "source_page_url": SOURCE,
                "source_file_url": "https://www.kaggle.com/api/v1/datasets/download/mbkinaci/fruit-images-for-object-detection?datasetVersionNumber=1",
                "source_dataset": "mbkinaci/fruit-images-for-object-detection v1",
                "license_or_terms": LICENSE, "downloaded_at": stamp,
                "sha256": sha256(out / ip), "group_id": group,
                "is_negative": str(not lines).lower(), "annotation_status": "VOC labeled",
                **{f"count_{c}": counts[c] for c in CLASSES},
            })
            split_counts[split] += 1

    fields = list(records[0]) if records else []
    with (out / "manifest.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields); writer.writeheader(); writer.writerows(records)
    (out / "data.yaml").write_text(
        f"path: {out}\ntrain: images/train\nval: images/val\nnc: 4\nnames: [apple, banana, pear, orange]\n")
    class_counts = Counter()
    for row in records:
        for c in CLASSES:
            class_counts[c] += int(row[f"count_{c}"])
    groups_by_split = {s: {r["group_id"] for r in records if r["split"] == s} for s in ("train", "val")}
    summary = {
        "source": SOURCE, "license": LICENSE, "archive": str(archive), "archive_sha256": sha256(archive),
        "conversion_script": "scripts/data/convert_case_fruit_kaggle.py", "classes": CLASSES,
        "source_split_mapping": {"train": "train", "test": "val"},
        "total_images": len(records), "split_images": dict(split_counts),
        "positive_images": sum(not r["is_negative"] == "true" for r in records),
        "negative_images": sum(r["is_negative"] == "true" for r in records),
        "object_counts": dict(class_counts), "unrepresented_classes": [c for c in CLASSES if not class_counts[c]],
        "cross_split_group_overlap": sorted(groups_by_split["train"] & groups_by_split["val"]),
        "note": "Dataset contains apple, banana, orange only; pear unsupported. Not sufficient for contract quotas; do not treat as complete frozen corpus."
    }
    split_objects = {s: {c: sum(int(r[f"count_{c}"]) for r in records if r["split"] == s) for c in CLASSES} for s in ("train", "val")}
    split_positive = {s: sum(r["split"] == s and r["is_negative"] == "false" for r in records) for s in ("train", "val")}
    split_negative = {s: sum(r["split"] == s and r["is_negative"] == "true" for r in records) for s in ("train", "val")}
    summary["split_object_counts"] = split_objects
    summary["split_positive_images"] = split_positive
    summary["split_negative_images"] = split_negative
    summary["contract_quota_check"] = {
        "total_ge_200": len(records) >= 200,
        "positive_ge_160": summary["positive_images"] >= 160,
        "negative_ge_40": summary["negative_images"] >= 40,
        "train_ge_150": split_counts["train"] >= 150,
        "train_positive_ge_120": split_positive["train"] >= 120,
        "train_negative_ge_30": split_negative["train"] >= 30,
        "val_ge_50": split_counts["val"] >= 50,
        "val_positive_ge_40": split_positive["val"] >= 40,
        "val_negative_ge_10": split_negative["val"] >= 10,
        "each_class_total_ge_60": all(class_counts[c] >= 60 for c in CLASSES),
        "each_class_train_ge_40": all(split_objects["train"][c] >= 40 for c in CLASSES),
        "each_class_val_ge_15": all(split_objects["val"][c] >= 15 for c in CLASSES),
    }
    (out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    (out / "sources.md").write_text(f"""# Source notes

- Dataset: [Fruit Images for Object Detection]({SOURCE})
- Archive: Kaggle dataset version 1, downloaded from the public Kaggle dataset API.
- License reported on Kaggle: {LICENSE}. Captured from the public dataset metadata on 2026-12-05.
- Annotation format: Pascal VOC XML, LabelImg. `train_zip/train` remains train; `test_zip/test` becomes val.
- Class map: apple=0, banana=1, pear=2 (absent), orange=3.
- This source has 300 total images (240/60) and only three of the four required classes. It is a useful baseline/source subset, not the contract-compliant full corpus. No empty-label negatives are present.
- `group_id` is source split plus image stem; keeping upstream split boundaries ensures no train/val group overlap.
- VOC boxes are converted from 1-based inclusive corners to zero-based pixel-edge YOLO normalized coordinates.
""")
    shutil.rmtree(extracted)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
