#!/usr/bin/env python3
"""Build a licensed real-photo pear training supplement from Wikimedia Commons.

Run: python3 scripts/data/prepare_pear_real_train.py
All sources and boxes are pinned below; train-only output is ignored under var/.
Boxes are manually reviewed pixel xyxy on the exact downloaded resolution.
"""
from __future__ import annotations

import csv
import hashlib
import json
import shutil
import subprocess
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "var/datasets/pear-real-train"
PEAR_CLASS_ID = 2

ITEMS = [
    {
        "key": "nashpati_cluster", "title": "Pear (Nashpati).JPG",
        "page": "https://commons.wikimedia.org/wiki/File:Pear_(Nashpati).JPG",
        "url": "https://thumb.wikimedia.org/wikipedia/commons/thumb/b/bc/Pear_%28Nashpati%29.JPG/960px-Pear_%28Nashpati%29.JPG",
        "original": "https://upload.wikimedia.org/wikipedia/commons/b/bc/Pear_%28Nashpati%29.JPG",
        "license": "CC0", "credit": "Miansari66", "width": 960, "height": 720,
        "note": "Five whole pear fruits on a plain light background.",
        "boxes": [(177, 123, 435, 379), (392, 115, 576, 366), (564, 157, 782, 393),
                  (244, 337, 484, 616), (458, 301, 664, 565)],
    },
    {
        "key": "red_sienna_single", "title": "Red Sienna Pride pear Australian.jpg",
        "page": "https://commons.wikimedia.org/wiki/File:Red_Sienna_Pride_pear_Australian.jpg",
        "url": "https://upload.wikimedia.org/wikipedia/commons/4/4b/Red_Sienna_Pride_pear_Australian.jpg",
        "original": "https://upload.wikimedia.org/wikipedia/commons/4/4b/Red_Sienna_Pride_pear_Australian.jpg",
        "license": "CC0", "credit": "ZELSC", "width": 717, "height": 901,
        "note": "One intact Red Sienna Pride pear; plain tabletop scene.",
        "boxes": [(50, 50, 661, 824)],
    },
    {
        "key": "vicol_pear_single", "title": "Pears-Fruit 13686-480x360 (4900266690).jpg",
        "page": "https://commons.wikimedia.org/wiki/File:Pears-Fruit_13686-480x360_(4900266690).jpg",
        "url": "https://upload.wikimedia.org/wikipedia/commons/c/c9/Pears-Fruit_13686-480x360_%284900266690%29.jpg",
        "original": "https://upload.wikimedia.org/wikipedia/commons/c/c9/Pears-Fruit_13686-480x360_%284900266690%29.jpg",
        "license": "CC BY 2.0", "credit": "Emilian Robert Vicol",
        "width": 480, "height": 360,
        "note": "One intact whole pear on a light background.",
        "boxes": [(57, 55, 436, 307)],
    },
    {
        "key": "harbourside_packham_market", "title": "Pears (Packham) - Harbourside Market, Wellington, New Zealand - DSC09827.jpg",
        "page": "https://commons.wikimedia.org/wiki/File:Pears_(Packham)_-_Harbourside_Market,_Wellington,_New_Zealand_-_DSC09827.jpg",
        "url": "https://upload.wikimedia.org/wikipedia/commons/thumb/7/79/Pears_%28Packham%29_-_Harbourside_Market%2C_Wellington%2C_New_Zealand_-_DSC09827.jpg/960px-Pears_%28Packham%29_-_Harbourside_Market%2C_Wellington%2C_New_Zealand_-_DSC09827.jpg",
        "original": "https://upload.wikimedia.org/wikipedia/commons/7/79/Pears_%28Packham%29_-_Harbourside_Market%2C_Wellington%2C_New_Zealand_-_DSC09827.jpg",
        "license": "CC0", "credit": "Daderot", "width": 960, "height": 640,
        "note": "Dense single-class market bin; boxes cover visually distinct visible pear fruits.",
        "boxes": [(306,0,427,121),(430,0,555,127),(591,0,708,113),(764,0,886,113),(842,45,958,163),
                  (68,77,181,207),(176,83,292,221),(264,17,393,182),(385,82,508,214),(505,47,628,218),(646,81,775,228),(758,73,887,215),(872,113,959,250),
                  (34,186,164,335),(153,185,281,332),(271,148,391,315),(380,180,505,326),(492,171,623,348),(607,144,741,325),(724,173,863,339),(843,205,959,366),
                  (20,319,165,483),(148,307,281,474),(265,290,397,485),(384,302,527,473),(516,327,659,497),(653,315,794,504),(785,298,951,497),
                  (0,450,150,639),(142,442,296,639),(291,430,440,639),(429,443,579,639),(568,457,743,639),(730,449,906,639),(900,452,959,639)],
    },
    {
        "key": "asian_pear_tree_andwatson", "title": "Asian.pear-Pyrus.pyrifolia-04.jpg",
        "page": "https://commons.wikimedia.org/wiki/File:Asian.pear-Pyrus.pyrifolia-04.jpg",
        "url": "https://upload.wikimedia.org/wikipedia/commons/thumb/1/16/Asian.pear-Pyrus.pyrifolia-04.jpg/960px-Asian.pear-Pyrus.pyrifolia-04.jpg",
        "original": "https://upload.wikimedia.org/wikipedia/commons/1/16/Asian.pear-Pyrus.pyrifolia-04.jpg",
        "license": "CC BY 2.0", "credit": "Andrew Watson (AndWat)", "width": 960, "height": 720,
        "note": "Asian pear (Pyrus pyrifolia) orchard scene; visible whole pears among foliage.",
        "boxes": [(502,87,724,326),(440,269,615,449),(695,191,850,368),(198,346,390,570),
                  (439,389,586,533),(265,515,354,610),(500,480,613,584),(805,380,944,610),(443,575,532,680)],
    },
    {
        "key": "pear_tree_pair_bicanski", "title": "Pear fruit.jpg",
        "page": "https://commons.wikimedia.org/wiki/File:Pear_fruit.jpg",
        "url": "https://upload.wikimedia.org/wikipedia/commons/thumb/0/02/Pear_fruit.jpg/960px-Pear_fruit.jpg",
        "original": "https://upload.wikimedia.org/wikipedia/commons/0/02/Pear_fruit.jpg",
        "license": "Public domain", "credit": "Dusan Bicanski", "width": 960, "height": 724,
        "note": "Two whole tree-grown pears, both clearly visible, foliage background.",
        "boxes": [(492,158,652,477),(643,215,748,450)],
    },
    {
        "key": "pear_basket_chernilevsky", "title": "Pears in basket 2022 G1.jpg",
        "page": "https://commons.wikimedia.org/wiki/File:Pears_in_basket_2022_G1.jpg",
        "url": "https://upload.wikimedia.org/wikipedia/commons/thumb/d/d3/Pears_in_basket_2022_G1.jpg/960px-Pears_in_basket_2022_G1.jpg",
        "original": "https://upload.wikimedia.org/wikipedia/commons/d/d3/Pears_in_basket_2022_G1.jpg",
        "license": "CC BY-SA 4.0", "credit": "George Chernilevsky", "width": 960, "height": 960,
        "note": "Whole pears in a basket; visible fruit partly overlaps.",
        "boxes": [(397,255,515,411),(496,254,677,443),(637,288,787,478),(281,320,423,494),
                  (391,338,617,540),(580,349,803,523),(226,486,471,685),(430,499,624,700),(610,495,824,680)],
    },
    {
        "key": "red_pears_hypermarket", "title": "Red pears in a wicker basket at a Carrefour hypermarket, São Paulo.jpg",
        "page": "https://commons.wikimedia.org/wiki/File:Red_pears_in_a_wicker_basket_at_a_Carrefour_hypermarket,_S%C3%A3o_Paulo.jpg",
        "url": "https://upload.wikimedia.org/wikipedia/commons/thumb/2/2f/Red_pears_in_a_wicker_basket_at_a_Carrefour_hypermarket%2C_S%C3%A3o_Paulo.jpg/960px-Red_pears_in_a_wicker_basket_at_a_Carrefour_hypermarket%2C_S%C3%A3o_Paulo.jpg",
        "original": "https://upload.wikimedia.org/wikipedia/commons/2/2f/Red_pears_in_a_wicker_basket_at_a_Carrefour_hypermarket%2C_S%C3%A3o_Paulo.jpg",
        "license": "CC0", "credit": "Wilfredo Rodríguez (Wilfredor)", "width": 960, "height": 720,
        "note": "Retail bin of wrapped whole red pears; densely packed and partly overlapping.",
        "boxes": [(112,140,261,321),(235,59,379,250),(368,61,524,264),(513,64,698,255),(658,124,766,291),
                  (54,294,228,468),(198,250,366,448),(345,292,508,475),(477,256,638,449),(613,271,785,468),
                  (54,438,216,636),(202,422,375,598),(352,416,518,591),(494,416,666,599),(647,416,811,603),(783,347,922,529),
                  (144,570,300,719),(290,551,464,719),(445,547,610,719),(603,540,781,719)],
    },
    {
        "key": "garden_pear_basket_shixart", "title": "Basket of fresh pears on a chair in a garden setting in Bistrica Serbia.jpg",
        "page": "https://commons.wikimedia.org/wiki/File:Basket_of_fresh_pears_on_a_chair_in_a_garden_setting_in_Bistrica_Serbia.jpg",
        "url": "https://upload.wikimedia.org/wikipedia/commons/thumb/5/54/Basket_of_fresh_pears_on_a_chair_in_a_garden_setting_in_Bistrica_Serbia.jpg/960px-Basket_of_fresh_pears_on_a_chair_in_a_garden_setting_in_Bistrica_Serbia.jpg",
        "original": "https://upload.wikimedia.org/wikipedia/commons/5/54/Basket_of_fresh_pears_on_a_chair_in_a_garden_setting_in_Bistrica_Serbia.jpg",
        "license": "CC BY 2.0", "credit": "Shixart1985 (Nenad Stojković)", "width": 960, "height": 1440,
        "note": "Whole pears in garden basket; partial occlusion by other pears and basket edge.",
        "boxes": [(417,757,532,913),(493,780,617,926),(604,793,740,946),(711,817,840,968),
                  (306,832,450,1001),(426,889,564,1039),(558,888,694,1052),(697,914,838,1069),
                  (266,1001,407,1170),(395,1032,535,1194),(521,1053,670,1216),(674,1052,822,1223)],
    },
    {
        "key": "bosc_market_prosperosity", "title": "Bosc pears 20250415 133204.jpg",
        "page": "https://commons.wikimedia.org/wiki/File:Bosc_pears_20250415_133204.jpg",
        "url": "https://upload.wikimedia.org/wikipedia/commons/thumb/2/2f/Bosc_pears_20250415_133204.jpg/960px-Bosc_pears_20250415_133204.jpg",
        "original": "https://upload.wikimedia.org/wikipedia/commons/2/2f/Bosc_pears_20250415_133204.jpg",
        "license": "CC BY 4.0", "credit": "Prosperosity", "width": 960, "height": 1280,
        "note": "Bosc pear retail bin with visible whole pears; neighboring produce bins are other pears.",
        "boxes": [(0,612,155,884),(119,626,289,914),(258,618,417,923),(392,620,551,938),(532,617,688,938),(668,622,835,937),(813,631,959,927),
                  (0,834,158,1051),(130,857,284,1073),(264,849,429,1086),(411,850,576,1098),(556,849,718,1102),(701,850,863,1098),(838,858,959,1091),
                  (0,1004,164,1207),(140,1017,296,1215),(278,1014,448,1223),(424,1008,592,1238),(568,1017,735,1234),(709,1010,877,1237),(846,1017,959,1229)],
    },
    {
        "key": "pears_two_martinthoma", "title": "Pears-2.jpg",
        "page": "https://commons.wikimedia.org/wiki/File:Pears-2.jpg",
        "url": "https://upload.wikimedia.org/wikipedia/commons/thumb/1/1f/Pears-2.jpg/960px-Pears-2.jpg",
        "original": "https://upload.wikimedia.org/wikipedia/commons/1/1f/Pears-2.jpg",
        "license": "CC0", "credit": "MartinThoma", "width": 960, "height": 960,
        "note": "Two intact overlapping pears on a plain background.",
        "boxes": [(42,46,616,789),(198,48,826,816)],
    },
    {
        "key": "pear_in_bottle_tangopaso", "title": "Pear in a bottle.jpg",
        "page": "https://commons.wikimedia.org/wiki/File:Pear_in_a_bottle.jpg",
        "url": "https://upload.wikimedia.org/wikipedia/commons/thumb/6/6c/Pear_in_a_bottle.jpg/960px-Pear_in_a_bottle.jpg",
        "original": "https://upload.wikimedia.org/wikipedia/commons/6/6c/Pear_in_a_bottle.jpg",
        "license": "Public domain", "credit": "Tangopaso", "width": 960, "height": 1280,
        "note": "One whole pear inside a glass bottle, a market product display context.",
        "boxes": [(376,583,565,987)],
    },
]


def run(*args: str) -> bytes:
    return subprocess.check_output(args, timeout=60)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def main() -> None:
    creators = [item["credit"] for item in ITEMS]
    if len(set(creators)) != len(creators):
        raise ValueError("Every selected source must have a distinct photographer/credit")
    if len({item["page"] for item in ITEMS}) != len(ITEMS):
        raise ValueError("Duplicate Commons source page")
    if OUT.exists():
        shutil.rmtree(OUT)
    (OUT / "images/train").mkdir(parents=True)
    (OUT / "labels/train").mkdir(parents=True)
    stamp = datetime.now(timezone.utc).isoformat()
    rows = []
    count = 0
    for item in ITEMS:
        image_path = OUT / "images/train" / f"{item['key']}.jpg"
        run("curl", "--retry", "3", "--max-time", "45", "-fsSL", "-A", "airiHak-pear-train/1.0", item["url"], "-o", str(image_path))
        with Image.open(image_path) as im:
            im.verify()
        with Image.open(image_path) as im:
            width, height = im.size
        if (width, height) != (item["width"], item["height"]):
            raise ValueError(f"Pinned source changed size for {item['title']}: {width}x{height}")
        lines = []
        for x1, y1, x2, y2 in item["boxes"]:
            if not (0 <= x1 < x2 <= width and 0 <= y1 < y2 <= height):
                raise ValueError(f"Invalid bbox in {item['key']}: {(x1,y1,x2,y2)}")
            cx, cy = (x1 + x2) / (2 * width), (y1 + y2) / (2 * height)
            bw, bh = (x2 - x1) / width, (y2 - y1) / height
            lines.append(f"{PEAR_CLASS_ID} {cx:.8f} {cy:.8f} {bw:.8f} {bh:.8f}")
        label_path = OUT / "labels/train" / f"{item['key']}.txt"
        label_path.write_text("\n".join(lines) + "\n")
        count += len(lines)
        rows.append({
            "image_id": item["key"], "relative_path": f"images/train/{image_path.name}",
            "label_path": f"labels/train/{label_path.name}", "split": "train",
            "source_page_url": item["page"], "source_file_url": item["original"],
            "source_dataset": "Wikimedia Commons", "license_or_terms": item["license"],
            "credit": item["credit"], "downloaded_at": stamp,
            "sha256": sha256(image_path), "group_id": f"commons:{item['credit']}:{item['key']}",
            "annotation_status": "manual, visually reviewed", "review_note": item["note"],
            "width": width, "height": height, "pear_count": len(lines),
        })
    with (OUT / "manifest.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0])); writer.writeheader(); writer.writerows(rows)
    (OUT / "data.yaml").write_text(
        f"path: {OUT}\ntrain: images/train\nnc: 4\nnames: [apple, banana, pear, orange]\n# Train-only supplemental source; no val split.\n")
    summary = {
        "dataset": "pear-real-train", "purpose": "train-only pear photo supplement",
        "class_id": PEAR_CLASS_ID, "images": len(rows), "pear_instances": count,
        "unique_source_pages": len({r["source_page_url"] for r in rows}),
        "unique_groups": len({r["group_id"] for r in rows}), "retrieved_at": stamp,
        "unique_creators": len({r["credit"] for r in rows}),
        "limitations": ["Train-only supplement; use one author group per split and keep all source groups out of validation and test.",
                        "Dense market/basket bboxes are manual; inspect overlays before making a frozen training release."],
    }
    (OUT / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    (OUT / "sources.md").write_text("""# Pear photo training supplement

This is a train-only first batch of real whole-pear photos. Bounding boxes are manually reviewed on each exact source image. `manifest.csv` preserves the Wikimedia page, file URL, source license, credit, retrieval time, hash and independent source group. Attribution/license requirements apply per file; preserve these fields when moving examples into another training dataset. No validation or test split is provided.
""")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
