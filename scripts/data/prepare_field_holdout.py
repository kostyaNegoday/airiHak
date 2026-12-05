#!/usr/bin/env python3
"""Fetch a tiny, manually boxed Wikimedia field holdout (never train data).

Run: python3 scripts/data/prepare_field_holdout.py
Output defaults to var/datasets/field_holdout/reviewed-v2.
Requires curl and Pillow. Boxes below are hand-reviewed pixel xyxy coordinates
on the exact Wikimedia thumbnail sizes (1280px max) fetched by this script.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import shutil
import subprocess
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote

from PIL import Image, ImageOps

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_OUT = ROOT / "var/datasets/field_holdout/reviewed-v2"
CLASSES = {"apple": 0, "banana": 1, "pear": 2, "orange": 3}

# These are deliberate manual annotations, in source-image pixel coordinates.
# Records not in this table are explicitly out of scope (grapes, longans,
# dragonfruit, etc.). Synthetic fruit receives an empty label file.
ITEMS = [
    {
        "key": "four_pears", "title": "File:Four pears.jpg", "license": "CC BY-SA 4.0",
        "credit": "Rhododendrites", "note": "Four clearly separated whole pears.",
        "boxes": [(2, 82, 122, 450, 574), (2, 355, 190, 660, 573),
                  (2, 644, 180, 916, 572), (2, 903, 191, 1210, 573)],
    },
    {
        "key": "single_danjou_pear", "title": "File:D'anjou pear.jpg", "license": "CC BY-SA 4.0",
        "credit": "Rhododendrites", "note": "Single whole pear; fruit and stem included.",
        "boxes": [(2, 282, 78, 1009, 1053)],
    },
    {
        "key": "basket_mixed_fruit", "title": "File:A few fruits in the basket.jpg", "license": "CC BY 3.0",
        "credit": "Fitrah 9131", "note": "Mixed real fruit: four apples, two bananas, orange. Non-target fruit deliberately unlabeled.",
        "boxes": [(0, 193, 145, 441, 386), (0, 148, 367, 458, 609),
                  (0, 72, 524, 379, 829), (0, 359, 496, 684, 839),
                  (1, 716, 587, 997, 745), (1, 707, 435, 1157, 844),
                  (3, 804, 204, 1008, 409)],
    },
    {
        "key": "pear_studio_single", "title": "File:PearPhoto.jpg", "license": "CC BY-SA 3.0",
        "credit": "FoeNyx", "note": "Single whole studio-photographed pear, distinct source and author.",
        "thumb_width": 960, "boxes": [(2, 22, 10, 271, 415)],
    },
    {
        "key": "pear_studio_blurred", "title": "File:A pear.jpg", "license": "CC0 1.0",
        "credit": "Corn cheese", "note": "One whole pear; low-resolution but distinct silhouette and clean single-fruit frame.",
        "thumb_width": 960, "boxes": [(2, 74, 270, 828, 1227)],
    },
    {
        "key": "pear_tree_single", "title": "File:Pear (Pyrus communis) (19691456728).jpg", "license": "CC BY-SA 2.0",
        "credit": "Peter O'Connor aka anemoneprojectors", "note": "One whole pear on tree, distinct photographer/source.",
        "thumb_width": 960, "boxes": [(2, 318, 143, 574, 570)],
    },
    {
        "key": "sliced_kiwiberries", "title": "File:Whole and sliced kiwiberries.jpg", "license": "CC0 1.0",
        "credit": "Fumikas Sagisavas", "note": "Whole and sliced kiwiberries only; no apple, banana, pear, or orange targets.",
        "thumb_width": 960, "boxes": [],
    },
    {
        "key": "sliced_watermelon", "title": "File:Sliced Watermelon fruit.jpg", "license": "CC0 1.0",
        "credit": "Fatimah Bello", "note": "Cut watermelon only; no apple, banana, pear, or orange targets.",
        "thumb_width": 960, "boxes": [],
    },
]


def run(*args: str) -> bytes:
    return subprocess.check_output(args, timeout=60)


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def api(title: str, width: int) -> dict:
    from urllib.parse import urlencode
    url = "https://commons.wikimedia.org/w/api.php?" + urlencode({
        "action": "query", "titles": title, "prop": "imageinfo",
        "iiprop": "url|extmetadata", "iiurlwidth": width, "format": "json",
    })
    data = json.loads(run("curl", "-fsSL", "-A", "airiHak-field-holdout/1.0", url))
    page = next(iter(data["query"]["pages"].values()))
    if "imageinfo" not in page:
        raise RuntimeError(f"Commons source disappeared: {title}")
    return page["imageinfo"][0]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    out = parser.parse_args().out
    out.mkdir(parents=True, exist_ok=False)
    (out / "images").mkdir()
    (out / "labels").mkdir()
    rows, object_counts = [], Counter()
    stamp = datetime.now(timezone.utc).isoformat()
    locally_screened = {"four_pears": "00.jpg", "single_danjou_pear": "01.jpg",
                        "basket_mixed_fruit": "10.jpg",
                        "pear_studio_single": "pearphoto.jpg", "pear_studio_blurred": "apear.jpg",
                        "pear_tree_single": "pearpyrus.jpg", "sliced_kiwiberries": "kiwi.jpg",
                        "sliced_watermelon": "watermelon.jpg"}
    for item in ITEMS:
        ii = api(item["title"], item.get("thumb_width", 1280))
        src = ii.get("thumburl") or ii["url"]
        image_path = out / "images" / f"{item['key']}.jpg"
        screened = ROOT / "var/datasets/field_holdout/candidates" / locally_screened[item["key"]]
        if screened.is_file():
            shutil.copy2(screened, image_path)
        else:
            run("curl", "--max-time", "45", "-fsSL", "-A", "airiHak-field-holdout/1.0", src, "-o", str(image_path))
        with Image.open(image_path) as im:
            im.verify()
        with Image.open(image_path) as im:
            w, h = ImageOps.exif_transpose(im).size
        lines, counts = [], Counter()
        for cls, x1, y1, x2, y2 in item["boxes"]:
            if not (0 <= x1 < x2 <= w and 0 <= y1 < y2 <= h):
                raise ValueError(f"Bad bbox in {item['key']}: {(x1,y1,x2,y2)} for {w}x{h}")
            cx, cy = (x1+x2)/(2*w), (y1+y2)/(2*h)
            bw, bh = (x2-x1)/w, (y2-y1)/h
            lines.append(f"{cls} {cx:.8f} {cy:.8f} {bw:.8f} {bh:.8f}")
            counts[cls] += 1
        label_path = out / "labels" / f"{item['key']}.txt"
        label_path.write_text("\n".join(lines) + ("\n" if lines else ""))
        for cls, n in counts.items():
            object_counts[cls] += n
        rows.append({
            "image_id": item["key"], "relative_path": f"images/{image_path.name}",
            "label_path": f"labels/{label_path.name}", "split": "holdout",
            "source_page_url": ii.get("descriptionurl", f"https://commons.wikimedia.org/wiki/{quote(item['title'].replace(' ', '_'))}"),
            "source_file_url": ii["url"], "download_url": src,
            "source_dataset": "Wikimedia Commons", "license_or_terms": item["license"],
            "credit": item["credit"], "downloaded_at": stamp,
            "sha256": sha256(image_path), "group_id": f"commons:{item['key']}",
            "is_negative": str(not item["boxes"]).lower(), "annotation_status": "manual, visually reviewed",
            "review_note": item["note"], "width": w, "height": h,
            **{f"count_{name}": counts[cls] for name, cls in CLASSES.items()},
        })
    fields = list(rows[0])
    with (out / "manifest.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields); writer.writeheader(); writer.writerows(rows)
    (out / "data.yaml").write_text("path: .\ntest: images\nnc: 4\nnames: [apple, banana, pear, orange]\n# Holdout-only: intentionally has no train or val split.\n")
    summary = {
        "purpose": "manually verified field holdout; all images are assigned only to holdout",
        "annotation_revision": 2,
        "classes": CLASSES, "images": len(rows), "positive_images": sum(bool(i["boxes"]) for i in ITEMS),
        "negative_images": sum(not bool(i["boxes"]) for i in ITEMS),
        "object_counts": {name: object_counts[cls] for name, cls in CLASSES.items()},
        "split": "holdout only", "cross_split_leakage_check": "not applicable: no train/val split",
        "limitations": ["Small exploratory holdout, not a training corpus or contract-quota dataset.",
                        "Partly eaten pear collage was excluded from the corpus because composite panels make per-instance ground truth ambiguous.",
                        "No cut or peeled apple, banana, pear, or orange examples; sliced negatives are only kiwiberries and watermelon.",
                        "Hard negatives beyond other sliced fruit are not represented.",
                        "Wikimedia Commons sources have varied licenses; retain per-image credit and license in the manifest."],
    }
    (out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    (out / "sources.md").write_text("""# Field holdout provenance and review

Every included image was opened and visually reviewed before annotating. Bounding boxes are manual pixel-coordinate boxes and converted to YOLO labels by `scripts/data/prepare_field_holdout.py`. The manifest preserves each Wikimedia Commons file page, original URL, source license and attribution. No images are used for training; the corpus is intentionally outside the Kaggle train/val dataset.

Included: four whole pear varieties, one D'Anjou pear, three distinct independently authored real pear photos (one pear per photo), a mixed real fruit basket (four apples, two bananas, one orange), and two sliced-fruit negatives (kiwiberries and watermelon). Non-target fruits in the basket remain unlabeled by scope. Negative images have empty label files.

The `Pears whole and in different stages of eating.jpg` collage was reviewed then excluded: it contains real fruit, but its composite panels and partly eaten pears make complete, strict detection ground truth uncertain. It is not counted as a negative or a positive.

See `manifest.csv` for per-image provenance and `summary.json` for counts and limitations. CC BY/CC BY-SA reuse requires attribution and share-alike obligations as applicable; this metadata is retained rather than treating all files as public domain.
""")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
