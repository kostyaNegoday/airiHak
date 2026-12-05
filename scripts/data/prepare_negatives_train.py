#!/usr/bin/env python3
"""Build a small, train-only Commons hard-negative set for the fruit detector.

Run with ``uv run python scripts/data/prepare_negatives_train.py``. The
corpus is written only to ``var/datasets/negative-real-train``; it has no
validation split and must never be used for final evaluation.
"""

from __future__ import annotations

import argparse
import ast
import csv
import hashlib
import html
import json
import re
import shutil
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import unquote, urlparse

import httpx
import numpy as np
from PIL import Image, ImageDraw, ImageOps

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "var/datasets/negative-real-train"
API = "https://commons.wikimedia.org/w/api.php"
USER_AGENT = "AiriHakDatasetPrep/1.0 (https://github.com/kostyaNegoday/airiHak; educational fruit detector)"
CLASSES = ("apple", "banana", "pear", "orange")

# Three independently sourced batches. Visual content was reviewed from the
# batch contact sheets before inclusion. Frames containing any intact target
# fruit or a mixed fruit arrangement are deliberately omitted.
ITEMS = [
    # Batch 1: apple and banana cuts.
    (
        "batch1",
        "cut_apple",
        "Apple cuts of Esino Lario.jpg",
        "apple wedges on a plate; no intact apple",
    ),
    ("batch1", "cut_apple", "Apfel Convenience BMK.jpg", "packaged apple slices only"),
    (
        "batch1",
        "cut_apple",
        "2020-03-19 07 12 45 Red delicious apple slices in the Franklin Farm section of Oak Hill, Fairfax County, Virginia.jpg",
        "cut apple sections only",
    ),
    (
        "batch1",
        "cut_apple",
        "Morceaux de pommes lyophilisees.jpg",
        "freeze-dried apple pieces only",
    ),
    ("batch1", "cut_banana", "Banana slices.jpg", "banana cross-sections only"),
    (
        "batch1",
        "cut_banana",
        "Cross-Sections of Conjoined Bananas.jpg",
        "conjoined banana sections cut through the fruit",
    ),
    (
        "batch1",
        "cut_banana",
        "Conjoined bananas, sliced in a plate.jpg",
        "lengthwise cut conjoined bananas with peel; no whole banana",
    ),
    # Batch 2: orange and pear cuts.
    (
        "batch2",
        "cut_orange",
        "Sliced oranges on a cutting board with peel remnants and a knife nearby.jpg",
        "orange slices and peel pieces only",
    ),
    (
        "batch2",
        "cut_orange",
        "Blood orange sliced.jpg",
        "one blood orange cut into halves",
    ),
    (
        "batch2",
        "cut_orange",
        "FREE Refreshing Orange Slice Creative Commons (2421441730).jpg",
        "single orange cross-section in a water splash",
    ),
    ("batch2", "cut_pear", "Rozkrojená hruška.jpg", "one pear cut in half"),
    ("batch2", "cut_pear", "5pointed-pear.jpg", "pear cross-section only"),
    # Batch 3: realistic synthetic fruit, including apple/pear-shaped objects.
    (
        "batch3",
        "fake_fruit",
        "Früchte aus Glas in einer Holzschale-5795.jpg",
        "glass fruit models in a wooden bowl",
    ),
    (
        "batch3",
        "fake_fruit",
        "Sparkly artificial fruit.jpg",
        "sparkly artificial pear-shaped models",
    ),
    (
        "batch3",
        "fake_fruit",
        "Fake fruit on display in the Ho Chi Minh Museum in 2016.jpg",
        "museum display of artificial fruit",
    ),
    (
        "batch3",
        "fake_fruit",
        "Cromwell Giant Fruit.JPG",
        "oversized outdoor fruit sculptures including apple/pear forms",
    ),
]


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def plain(meta: dict, key: str) -> str:
    value = meta.get(key, {}).get("value", "")
    if not isinstance(value, str):
        value = str(value)
    return html.unescape(re.sub(r"<[^>]*>", "", value)).strip()


def title_key(value: str) -> str:
    value = unquote(value).replace("_", " ").strip()
    if value.startswith("File:"):
        value = value[5:]
    return re.sub(r"\s+", " ", value)


def commons_info(client: httpx.Client, title: str) -> dict:
    response = client.get(
        API,
        params={
            "action": "query",
            "titles": f"File:{title}",
            "prop": "imageinfo",
            "iiprop": "url|user|extmetadata",
            "iiurlwidth": 1280,
            "format": "json",
        },
    )
    if response.status_code == 429:
        time.sleep(max(2, min(int(response.headers.get("Retry-After", "5")), 30)))
        return commons_info(client, title)
    response.raise_for_status()
    page = next(iter(response.json().get("query", {}).get("pages", {}).values()), {})
    if not page.get("imageinfo"):
        raise RuntimeError(f"Commons title is unavailable: {title}")
    info = page["imageinfo"][0]
    meta = info.get("extmetadata", {})
    license_name = plain(meta, "LicenseShortName")
    if not license_name or not re.search(
        r"CC0|CC BY|Public domain|GFDL", license_name, re.I
    ):
        raise RuntimeError(f"No accepted open license for {title}: {license_name!r}")
    page_url = info.get("descriptionurl", "")
    if urlparse(page_url).hostname != "commons.wikimedia.org":
        raise RuntimeError(f"Unexpected Commons source URL for {title}")
    image_url = info.get("thumburl") or info["url"]
    if urlparse(image_url).hostname not in {
        "upload.wikimedia.org",
        "thumb.wikimedia.org",
    }:
        raise RuntimeError(f"Unexpected Commons image host for {title}")
    return {
        "page": page,
        "info": info,
        "meta": meta,
        "license": license_name,
        "image_url": image_url,
    }


def old_source_titles() -> set[str]:
    """Collect explicit Commons source titles from existing training scripts."""
    excluded: set[str] = set()
    for path in (
        ROOT / "scripts/data/add_hard_negatives.py",
        ROOT / "scripts/data/prepare_field_holdout.py",
    ):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in tree.body:
            if not isinstance(node, ast.Assign):
                continue
            names = {t.id for t in node.targets if isinstance(t, ast.Name)}
            if "COMMONS" in names:
                excluded.update(
                    n.value
                    for n in ast.walk(node.value)
                    if isinstance(n, ast.Constant) and isinstance(n.value, str)
                )
            if "ITEMS" in names:
                for d in (n for n in ast.walk(node.value) if isinstance(n, ast.Dict)):
                    for key, value in zip(d.keys, d.values):
                        if (
                            isinstance(key, ast.Constant)
                            and key.value == "title"
                            and isinstance(value, ast.Constant)
                        ):
                            excluded.add(value.value)
    return {title_key(title) for title in excluded}


def collect_existing_sources() -> set[str]:
    """Guard against reusing any recorded holdout or existing Commons source."""
    excluded = old_source_titles()
    manifest_paths = list((ROOT / "var/datasets").rglob("manifest.csv"))
    manifest_paths += list((ROOT / "var/datasets").rglob("negative_manifest.json"))
    manifest_paths += list((ROOT / "var/datasets").rglob("manifest.json"))

    def scan(value):
        if isinstance(value, dict):
            for key, child in value.items():
                if key in {"title", "source_title"} and isinstance(child, str):
                    excluded.add(title_key(child))
                elif isinstance(child, str) and "/wiki/File:" in child:
                    part = child.split("/wiki/File:", 1)[1].split("?", 1)[0]
                    excluded.add(title_key(part))
                else:
                    scan(child)
        elif isinstance(value, list):
            for child in value:
                scan(child)

    for path in manifest_paths:
        if path.is_relative_to(OUT):
            continue
        try:
            if path.suffix == ".csv":
                with path.open(newline="", encoding="utf-8") as stream:
                    for row in csv.DictReader(stream):
                        scan(row)
            else:
                scan(json.loads(path.read_text(encoding="utf-8")))
        except (OSError, json.JSONDecodeError, UnicodeDecodeError):
            continue
    return excluded


def perceptual_hash(path: Path) -> int:
    """Compact DCT hash used to reject exact/resized copies of existing data."""
    from PIL import Image

    with Image.open(path) as source:
        image = np.asarray(
            ImageOps.fit(
                source.convert("L"), (32, 32), method=Image.Resampling.LANCZOS
            ),
            dtype=np.float64,
        )
    n = 32
    x = np.arange(n)
    k = np.arange(8)[:, None]
    matrix = np.cos(np.pi * (2 * x[None, :] + 1) * k / (2 * n))
    matrix[0] *= 1 / np.sqrt(2)
    matrix *= np.sqrt(2 / n)
    low = matrix @ image @ matrix.T
    values = low[:8, :8].flatten()[1:]
    median = np.median(values)
    result = 0
    for bit, value in enumerate(values):
        if value > median:
            result |= 1 << bit
    return result


def hamming(a: int, b: int) -> int:
    return (a ^ b).bit_count()


def validate(
    records: list[dict],
    images: Path,
    labels: Path,
    old_titles: set[str],
    old_hashes: dict[Path, int],
) -> None:
    if not 15 <= len(records) <= 25:
        raise ValueError(
            f"Training hard-negative set must contain 15–25 photos; found {len(records)}"
        )
    if len({record["group_id"] for record in records}) != len(records):
        raise ValueError("Training photos must have independent Commons source pages")
    if len({record["sha256"] for record in records}) != len(records):
        raise ValueError("Duplicate normalized image content")
    selected_titles = {title_key(record["source_title"]) for record in records}
    if selected_titles & old_titles:
        raise ValueError(
            f"Source titles overlap existing training/holdout data: {sorted(selected_titles & old_titles)}"
        )
    counts = Counter(record["hard_negative_type"] for record in records)
    for kind in ("cut_apple", "cut_banana", "cut_orange", "cut_pear", "fake_fruit"):
        if counts[kind] == 0:
            raise ValueError(f"Missing training hard-negative category: {kind}")
    for record in records:
        image_path = images / Path(record["relative_path"]).name
        label_path = labels / Path(record["label_path"]).name
        if record["split"] != "train" or record["is_negative"] != "true":
            raise ValueError(f"Invalid split or negative flag: {record['image_id']}")
        if not record["source_page_url"].startswith(
            "https://commons.wikimedia.org/wiki/File:"
        ):
            raise ValueError(f"Missing Commons source: {record['image_id']}")
        if not record["license_or_terms"] or not record["credit"]:
            raise ValueError(f"Missing license or credit: {record['image_id']}")
        if not label_path.is_file() or label_path.read_text(encoding="utf-8"):
            raise ValueError(
                f"Missing or non-empty negative label: {record['image_id']}"
            )
        digest = perceptual_hash(image_path)
        overlaps = [
            (candidate, hamming(digest, old_hash))
            for candidate, old_hash in old_hashes.items()
            if hamming(digest, old_hash) <= 3
        ]
        if overlaps:
            closest = min(overlaps, key=lambda pair: pair[1])
            raise ValueError(
                f"Image appears to reuse/derive from existing data: {record['image_id']} near {closest[0]}"
            )
        with Image.open(image_path) as image:
            if image.size != (record["width"], record["height"]):
                raise ValueError(
                    f"Manifest dimensions differ from image: {record['image_id']}"
                )


def make_contact_sheet(records: list[dict], images: Path, destination: Path) -> None:
    selected = [
        record
        for record in records
        if record["batch"] == destination.stem.replace("review_", "")
    ]
    if destination.name == "review_contact_sheet.jpg":
        selected = records
    cell_w, cell_h, label_h, columns = 360, 290, 54, 4
    rows = (len(selected) + columns - 1) // columns
    sheet = Image.new(
        "RGB", (columns * cell_w, max(rows, 1) * (cell_h + label_h)), "white"
    )
    draw = ImageDraw.Draw(sheet)
    for index, record in enumerate(selected):
        with Image.open(images / Path(record["relative_path"]).name) as original:
            thumb = ImageOps.contain(
                original.convert("RGB"), (cell_w - 12, cell_h - 12)
            )
        x, y = (index % columns) * cell_w, (index // columns) * (cell_h + label_h)
        sheet.paste(
            thumb, (x + (cell_w - thumb.width) // 2, y + (cell_h - thumb.height) // 2)
        )
        draw.text((x + 8, y + cell_h + 2), record["image_id"], fill="black")
        draw.text((x + 8, y + cell_h + 23), record["review_note"], fill="#444444")
    sheet.save(destination, quality=90)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=OUT)
    parser.add_argument(
        "--force", action="store_true", help="replace the assigned output folder"
    )
    args = parser.parse_args()
    out = args.out.resolve()
    if out != OUT.resolve():
        raise ValueError(f"Output is restricted to {OUT}")
    old_titles = collect_existing_sources()
    duplicates = {title_key(title) for _, _, title, _ in ITEMS} & old_titles
    if duplicates:
        raise ValueError(
            f"Do not reuse existing training/holdout source titles: {sorted(duplicates)}"
        )
    if out.exists() and not args.force:
        raise FileExistsError(
            f"{out} already exists; inspect it or pass --force to rebuild this assigned output"
        )

    # Compare against the explicitly excluded hard-negative and field-holdout
    # assets. Source-title manifests below cover the remaining datasets.
    old_hashes: dict[Path, int] = {}
    comparison_roots = [
        ROOT / "var/datasets/negative-field-holdout/images",
        ROOT / "var/datasets/field_holdout/corpus/images",
        ROOT / "var/datasets/hard-negatives",
    ]
    for comparison_root in comparison_roots:
        for path in comparison_root.rglob("*") if comparison_root.exists() else ():
            if not path.is_file() or path.suffix.lower() not in {
                ".jpg",
                ".jpeg",
                ".png",
                ".webp",
            }:
                continue
            try:
                old_hashes[path] = perceptual_hash(path)
            except (OSError, ValueError):
                continue

    if out.exists():
        shutil.rmtree(out)
    images, labels = out / "images/train", out / "labels/train"
    images.mkdir(parents=True)
    labels.mkdir(parents=True)
    downloaded_at = datetime.now(timezone.utc).isoformat()
    records: list[dict] = []
    hashes: set[str] = set()
    with httpx.Client(
        timeout=httpx.Timeout(75, connect=20),
        headers={"User-Agent": USER_AGENT},
        follow_redirects=True,
    ) as client:
        for index, (batch, kind, title, note) in enumerate(ITEMS, start=1):
            item = commons_info(client, title)
            info, meta = item["info"], item["meta"]
            image_response = None
            for attempt in range(3):
                try:
                    image_response = client.get(item["image_url"])
                    image_response.raise_for_status()
                    break
                except httpx.HTTPError:
                    if attempt == 2:
                        raise
                    time.sleep(2**attempt)
            filename = f"{kind}_{index:02d}.jpg"
            image_path = images / filename
            from io import BytesIO

            with Image.open(BytesIO(image_response.content)) as source:
                normalized = ImageOps.exif_transpose(source).convert("RGB")
                normalized.thumbnail((1280, 1280), Image.Resampling.LANCZOS)
                width, height = normalized.size
                normalized.save(image_path, "JPEG", quality=94, optimize=True)
            digest = sha256(image_path)
            if digest in hashes:
                raise ValueError(f"Duplicate source image: {title}")
            hashes.add(digest)
            page_id = item["page"].get("pageid")
            image_id = Path(filename).stem
            label_path = labels / f"{image_id}.txt"
            label_path.write_text("")
            record = {
                "image_id": image_id,
                "batch": batch,
                "relative_path": f"images/train/{filename}",
                "label_path": f"labels/train/{label_path.name}",
                "split": "train",
                "hard_negative_type": kind,
                "source_title": item["page"].get("title", f"File:{title}"),
                "source_page_url": info.get("descriptionurl"),
                "source_file_url": info.get("url"),
                "download_url": item["image_url"],
                "source_dataset": "Wikimedia Commons",
                "license_or_terms": item["license"],
                "license_url": plain(meta, "LicenseUrl"),
                "credit": plain(meta, "Artist")
                or plain(meta, "Credit")
                or f"Uploader: {info.get('user', 'not supplied')}",
                "downloaded_at": downloaded_at,
                "sha256": digest,
                "group_id": f"commons:{page_id}",
                "is_negative": "true",
                "annotation_status": "manual visual review: only cut or synthetic target fruit; empty ground truth",
                "review_note": note,
                "width": width,
                "height": height,
                **{f"count_{name}": 0 for name in CLASSES},
            }
            records.append(record)
            time.sleep(0.75)
    validate(records, images, labels, old_titles, old_hashes)
    fields = list(records[0])
    with (out / "manifest.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(records)
    (out / "data.yaml").write_text(
        "path: .\ntrain: images/train\nnc: 4\nnames: [apple, banana, pear, orange]\n"
        "# Train-only supplemental hard negatives; deliberately has no val/test split.\n",
        encoding="utf-8",
    )
    make_contact_sheet(records, images, out / "review_contact_sheet.jpg")
    for batch in ("batch1", "batch2", "batch3"):
        make_contact_sheet(records, images, out / f"review_{batch}.jpg")
    counts = Counter(record["hard_negative_type"] for record in records)
    summary = {
        "purpose": "supplemental train-only hard negatives for cut target fruit and synthetic fruit",
        "source_dataset": "Wikimedia Commons",
        "split": "train only",
        "images": len(records),
        "positive_images": 0,
        "negative_images": len(records),
        "object_counts": {name: 0 for name in CLASSES},
        "negative_types": dict(counts),
        "independent_commons_pages": len({record["group_id"] for record in records}),
        "duplicate_sha256": False,
        "duplicate_or_derivative_check": "DCT perceptual hash compared against existing negative train and both field-holdout image sets; no matches within Hamming distance 3",
        "existing_source_title_check": "none of these Commons pages occur in existing manifests or hard-negative/holdout scripts",
        "limitations": [
            "Small supplementary training set, not a validation or evaluation set.",
            "Only cut fruit without intact target fruit and artificial fruit models receive empty labels.",
            "Wikimedia Commons licenses differ per file; preserve manifest attribution and license terms.",
        ],
    }
    (out / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    (out / "sources.md").write_text(
        "# Negative training set provenance\n\n"
        "This set contains three small, manually reviewed batches of cut fruit and artificial fruit photos. "
        "It is intended only as supplemental training data. It has no validation or test split. Each image has an "
        "empty YOLO label because visual review retained only cut target fruit or synthetic fruit with no intact "
        "target. Review the saved contact sheets and manifest before training or redistribution.\n\n"
        "The manifest records each Commons file page, original URL, selected thumbnail URL, per-file license, "
        "credit, timestamp, normalized-image SHA-256, page ID and dimensions. `summary.json` records source-title "
        "and perceptual-duplicate checks. CC BY and CC BY-SA attribution/share-alike requirements and the GFDL "
        "license terms remain attached to the files and must be honored when distributing copies or a derived corpus.\n",
        encoding="utf-8",
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
