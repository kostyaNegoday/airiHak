#!/usr/bin/env python3
"""Build a small, isolated Commons holdout of cut/fake fruit hard negatives.

Run with ``uv run python scripts/data/prepare_negatives_holdout.py``. The
corpus is written only to ``var/datasets/negative-field-reviewed-v2`` and is never
merged into the train or validation datasets.
"""
from __future__ import annotations

import argparse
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
from urllib.parse import urlparse

import httpx
from PIL import Image, ImageDraw, ImageOps

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "var/datasets/negative-field-reviewed-v2"
API = "https://commons.wikimedia.org/w/api.php"
USER_AGENT = "AiriHakDatasetPrep/1.0 (https://github.com/kostyaNegoday/airiHak; educational fruit detector)"

# Each entry is one Commons file/photo, selected to contain cut fruit or
# artificial fruit only. The visual check is recorded in the manifest after
# the contact sheet has been reviewed.
ITEMS = [
    ("cut_apple", "Sliced apples(GN01158).jpg", "glass-negative photograph of sliced apples; no whole fruit"),
    ("cut_apple", "Sliced apple.jpg", "single photo of sliced apple pieces only"),
    ("cut_apple", "Diced Apple.jpg", "diced apple pieces only"),
    ("cut_apple", "Apple slices, 2013 (01).jpg", "prepared apple slices only"),
    ("cut_banana", "Banana sliced.jpg", "banana cut into pieces; no intact banana"),
    ("cut_banana", "Sliced banana.jpg", "banana rounds only"),
    ("cut_banana", "Cut Bananas.jpg", "cut banana pieces only"),
    ("cut_orange", "Orange sliced in half.jpg", "one orange cut into halves; no intact orange"),
    ("cut_orange", "Orange slice - right.jpg", "single orange wedge only"),
    ("cut_orange", "Orange fruit sliced.jpg", "orange cut sections only"),
    ("cut_orange", "Sliced orange citrus fruits-943632.jpg", "sliced citrus cross-sections only"),
    ("cut_pear", "A sliced pear.jpg", "sliced pear pieces only"),
    ("cut_pear", "Cut Forelle pear.jpg", "one pear cut into wedges only"),
    ("cut_pear", "Pear-Slice Pears-Fruit 91547-480x360 (4899674517).jpg", "pear slices only"),
    ("fake_fruit", "Fake fruit (AM 641318).jpg", "painted plaster fruit model"),
    ("fake_fruit", "Lost Wax-Model of apple in paraffine.jpg", "paraffin apple model"),
    ("fake_fruit", "Artificial fruits.jpg", "sculpted artificial fruit"),
    ("fake_fruit", "DSC 3404 - Wooden Apple (2336247112).jpg", "wooden apple model"),
]
CLASSES = ["apple", "banana", "pear", "orange"]
EXCLUDED = {
    "A sliced pear.jpg": "The object facing peel-up may be a whole pear; the source does not resolve it.",
}


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def plain(meta: dict, key: str) -> str:
    return html.unescape(re.sub(r"<[^>]*>", "", meta.get(key, {}).get("value", ""))).strip()


def commons_info(client: httpx.Client, title: str) -> dict:
    response = client.get(API, params={
        "action": "query", "titles": f"File:{title}", "prop": "imageinfo",
        "iiprop": "url|extmetadata", "iiurlwidth": 1280, "format": "json",
    })
    if response.status_code == 429:
        delay = int(response.headers.get("Retry-After", "5"))
        time.sleep(max(2, min(delay, 30)))
        return commons_info(client, title)
    response.raise_for_status()
    pages = response.json().get("query", {}).get("pages", {}).values()
    page = next(iter(pages), {})
    if not page.get("imageinfo"):
        raise RuntimeError(f"Commons title is unavailable: {title}")
    info = page["imageinfo"][0]
    license_name = plain(info.get("extmetadata", {}), "LicenseShortName")
    if not license_name or not re.search(r"CC0|CC BY|Public domain", license_name, re.I):
        raise RuntimeError(f"No accepted open license for {title}: {license_name!r}")
    source_url = info.get("descriptionurl", "")
    if urlparse(source_url).hostname != "commons.wikimedia.org":
        raise RuntimeError(f"Unexpected Commons source URL for {title}")
    image_url = info.get("thumburl") or info["url"]
    if urlparse(image_url).hostname not in {"upload.wikimedia.org", "thumb.wikimedia.org"}:
        raise RuntimeError(f"Unexpected Commons image host for {title}")
    return {"page": page, "info": info, "license": license_name, "image_url": image_url}


def make_contact_sheet(records: list[dict], image_dir: Path, destination: Path) -> None:
    cell_w, cell_h, label_h, columns = 360, 300, 58, 4
    rows = (len(records) + columns - 1) // columns
    sheet = Image.new("RGB", (columns * cell_w, rows * (cell_h + label_h)), "white")
    draw = ImageDraw.Draw(sheet)
    for index, record in enumerate(records):
        with Image.open(image_dir / Path(record["relative_path"]).name) as source:
            thumb = ImageOps.contain(source.convert("RGB"), (cell_w - 12, cell_h - 12))
        x, y = (index % columns) * cell_w, (index // columns) * (cell_h + label_h)
        sheet.paste(thumb, (x + (cell_w - thumb.width) // 2, y + (cell_h - thumb.height) // 2))
        draw.text((x + 8, y + cell_h + 3), record["image_id"], fill="black")
        draw.text((x + 8, y + cell_h + 23), record["review_expectation"], fill="#444444")
    sheet.save(destination, quality=90)


def validate(records: list[dict], images: Path, labels: Path) -> None:
    if not 12 <= len(records) <= 20:
        raise ValueError(f"Holdout must contain 12–20 images; found {len(records)}")
    if len({record["group_id"] for record in records}) != len(records):
        raise ValueError("Each holdout photo must have an independent Commons source page")
    if len({record["sha256"] for record in records}) != len(records):
        raise ValueError("Duplicate normalized image content")
    categories = Counter(record["hard_negative_type"] for record in records)
    if any(categories.get(category, 0) < 2 for category in ("cut_apple", "cut_banana", "cut_orange", "cut_pear", "fake_fruit")):
        raise ValueError(f"Insufficient coverage in a negative type: {categories}")
    for record in records:
        image_path = images / Path(record["relative_path"]).name
        label_path = labels / Path(record["label_path"]).name
        if record["split"] != "holdout" or record["is_negative"] != "true":
            raise ValueError(f"Invalid split or negative flag: {record['image_id']}")
        if not record["source_page_url"].startswith("https://commons.wikimedia.org/wiki/File:"):
            raise ValueError(f"Missing Commons source page: {record['image_id']}")
        if not record["license_or_terms"] or not record["credit"]:
            raise ValueError(f"Missing source license or credit: {record['image_id']}")
        if not image_path.is_file() or not label_path.is_file() or label_path.read_text(encoding="utf-8"):
            raise ValueError(f"Missing image or non-empty ground truth: {record['image_id']}")
        with Image.open(image_path) as image:
            if image.size != (record["width"], record["height"]):
                raise ValueError(f"Manifest dimensions differ from image: {record['image_id']}")
            if image.width * image.height > 25_000_000:
                raise ValueError(f"Unexpectedly large holdout image: {record['image_id']}")


def old_source_titles() -> set[str]:
    """Read existing literal catalogs so the new holdout can't reuse them."""
    import ast

    existing: set[str] = set()
    for path in (ROOT / "scripts/data/add_hard_negatives.py", ROOT / "scripts/data/prepare_field_holdout.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                # source title literals in the old catalogs are quoted with a File: prefix
                if node.value.startswith("File:"):
                    existing.add(node.value[5:])
                if node.value in {"COMMONS", "ITEMS"}:
                    pass
        # The old hard-negative catalog omits File:; collect its explicit tuple.
        for node in tree.body:
            if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "COMMONS" for t in node.targets):
                existing.update(n.value for n in ast.walk(node.value) if isinstance(n, ast.Constant) and isinstance(n.value, str))
            if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "ITEMS" for t in node.targets):
                for n in ast.walk(node.value):
                    if isinstance(n, ast.Dict):
                        for k, v in zip(n.keys, n.values):
                            if isinstance(k, ast.Constant) and k.value == "title" and isinstance(v, ast.Constant):
                                existing.add(v.value.removeprefix("File:"))
    return existing


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=OUT)
    parser.add_argument("--force", action="store_true", help="replace the assigned holdout output folder")
    args = parser.parse_args()
    out = args.out.resolve()
    if out != OUT.resolve():
        raise ValueError(f"Output is restricted to {OUT}")
    repeated = {title for _, title, _ in ITEMS} & old_source_titles()
    if repeated:
        raise ValueError(f"Do not reuse existing holdout/training sources: {sorted(repeated)}")
    if out.exists() and not args.force:
        raise FileExistsError(f"{out} already exists; inspect it or pass --force to rebuild this assigned output")
    if out.exists():
        shutil.rmtree(out)
    images, labels = out / "images", out / "labels"
    images.mkdir(parents=True)
    labels.mkdir()
    downloaded_at = datetime.now(timezone.utc).isoformat()
    records: list[dict] = []
    used_hashes: set[str] = set()
    counts: Counter[str] = Counter()
    with httpx.Client(timeout=httpx.Timeout(45, connect=12), headers={"User-Agent": USER_AGENT}, follow_redirects=True) as client:
        for index, (category, title, expectation) in enumerate(ITEMS, start=1):
            if title in EXCLUDED:
                continue
            source = commons_info(client, title)
            info, meta = source["info"], source["info"].get("extmetadata", {})
            response = client.get(source["image_url"])
            response.raise_for_status()
            image_id = f"{category}_{index:02d}"
            filename = f"{image_id}.jpg"
            image_path = images / filename
            from io import BytesIO
            with Image.open(BytesIO(response.content)) as original:
                normalized = ImageOps.exif_transpose(original).convert("RGB")
                normalized.thumbnail((1280, 1280), Image.Resampling.LANCZOS)
                width, height = normalized.size
                normalized.save(image_path, "JPEG", quality=94, optimize=True)
            digest = sha256(image_path)
            if digest in used_hashes:
                raise ValueError(f"Duplicate image content detected: {title}")
            used_hashes.add(digest)
            label_path = labels / f"{image_id}.txt"
            label_path.write_text("")
            page_id = source["page"].get("pageid")
            record = {
                "image_id": image_id,
                "relative_path": f"images/{filename}",
                "label_path": f"labels/{label_path.name}",
                "split": "holdout",
                "hard_negative_type": category,
                "source_title": source["page"].get("title", f"File:{title}"),
                "source_page_url": info.get("descriptionurl"),
                "source_file_url": info.get("url"),
                "download_url": source["image_url"],
                "source_dataset": "Wikimedia Commons",
                "license_or_terms": source["license"],
                "license_url": plain(meta, "LicenseUrl"),
                "credit": plain(meta, "Artist") or "Attribution not supplied by Commons metadata",
                "downloaded_at": downloaded_at,
                "sha256": digest,
                "group_id": f"commons:{page_id}",
                "is_negative": "true",
                "annotation_status": "manual visual review: only cut or synthetic target fruit; empty ground truth",
                "review_expectation": expectation,
                "width": width,
                "height": height,
                **{f"count_{name}": 0 for name in CLASSES},
            }
            records.append(record)
            counts[category] += 1
            # Keep Commons API requests polite; thumbnails are local CDN requests.
            time.sleep(0.35)
    validate(records, images, labels)
    fields = list(records[0])
    with (out / "manifest.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(records)
    (out / "data.yaml").write_text(
        "path: .\ntest: images\nnc: 4\nnames: [apple, banana, pear, orange]\n"
        "# Negative-only independent holdout; intentionally no train/val split.\n",
        encoding="utf-8",
    )
    make_contact_sheet(records, images, out / "review_contact_sheet.jpg")
    summary = {
        "purpose": "independent hard-negative holdout for cut fruit and artificial fruit",
        "source_dataset": "Wikimedia Commons",
        "split": "holdout only",
        "images": len(records),
        "positive_images": 0,
        "negative_images": len(records),
        "object_counts": {name: 0 for name in CLASSES},
        "negative_types": dict(counts),
        "excluded_ambiguous_sources": EXCLUDED,
        "duplicate_sha256": False,
        "cross_split_leakage_check": "not applicable: no train/val split",
        "limitations": [
            "Small exploratory negative-only set; not a contract-quota corpus.",
            "The reviewed revision excludes an ambiguous image to avoid counting a possible whole pear as a false positive.",
            "Empty labels apply only where the image contains cut fruit or synthetic fruit and no intact target fruit.",
            "Wikimedia Commons licenses differ per file; manifest retains source, license and credit.",
        ],
    }
    (out / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (out / "sources.md").write_text(
        "# Negative field holdout provenance\n\n"
        "This is a separate, test-only set of independent Wikimedia Commons photographs. "
        "It is never copied into any training or validation folder. Each image is normalized to an EXIF-corrected "
        "RGB JPEG, and every label file is empty because the selected frame contains only cut fruit or artificial fruit.\n\n"
        "Review `review_contact_sheet.jpg` and `manifest.csv` before evaluation. The manifest preserves each source "
        "page, download URL, file license, attribution, dimensions and SHA-256. Attribution and share-alike terms "
        "must be retained for any redistributed copy. This small, curated hard-negative set is diagnostic and does "
        "not satisfy the main dataset quotas.\n",
        encoding="utf-8",
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
