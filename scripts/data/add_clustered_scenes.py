"""Append train-only Fruits-360 compositions with partially overlapping fruit."""

import argparse
import json
import random
import shutil
from collections import Counter
from pathlib import Path

import numpy as np
from PIL import Image, ImageChops, ImageEnhance, ImageFilter

from scripts.prepare_fruits360 import CLASSES, SIZE, cutout


def occluded_masks(visible, mask):
    return [ImageChops.subtract(candidate, mask) for candidate in visible]


def foreground(patch, rng):
    rotated = patch.rotate(rng.uniform(-180, 180), Image.Resampling.BICUBIC, expand=True)
    cropped = rotated.crop(rotated.getbbox())
    span = rng.randint(120, 236)
    width, height = (round(side * span / max(cropped.size)) for side in cropped.size)
    return cropped.resize((width, height), Image.Resampling.LANCZOS)


def board(rng):
    tint = rng.choice(((172, 158, 133), (186, 178, 165), (218, 210, 192),
                       (118, 113, 109), (125, 141, 130), (153, 113, 88)))
    noise = np.random.default_rng(rng.getrandbits(32)).normal(0, 3.2, (SIZE, SIZE, 1))
    x = np.linspace(-1, 1, SIZE)[None, :]
    y = np.linspace(-1, 1, SIZE)[:, None]
    light = rng.uniform(-24, 24) * x + rng.uniform(-20, 20) * y - 10 * (x*x + y*y)
    colors = np.clip(np.asarray(tint) + light[:, :, None] + noise, 0, 255).astype(np.uint8)
    return Image.fromarray(colors)


def compose(pool, rng, focus=None):
    canvas = board(rng)
    if focus is None:
        classes = rng.sample(CLASSES, rng.choice((2, 3, 4)))
        classes += rng.choices(classes, k=rng.randint(1, 3))
    else:
        classes = [focus] * rng.randint(3, 5)
        classes += rng.sample([fruit for fruit in CLASSES if fruit != focus], rng.randint(1, 2))
        rng.shuffle(classes)
    minimum_visible = .46 if focus is None else .30
    center = (rng.randint(160, 350), rng.randint(160, 350))
    visible = []
    objects = []
    for category in classes:
        record, original = rng.choice(pool[category])
        patch = foreground(original, rng)
        alpha = patch.getchannel("A")
        width, height = patch.size
        for _ in range(32):
            left = round(rng.gauss(center[0] - width / 2, 82))
            top = round(rng.gauss(center[1] - height / 2, 76))
            left = max(-width // 5, min(SIZE - width * 4 // 5, left))
            top = max(-height // 5, min(SIZE - height * 4 // 5, top))
            mask = Image.new("L", canvas.size)
            mask.paste(alpha.point([0] * 128 + [255] * 128), (left, top))
            clipped = int(np.count_nonzero(mask))
            remaining = occluded_masks(visible, mask)
            if any(np.count_nonzero(area) < row["initial_visible_px"] * minimum_visible
                   for row, area in zip(objects, remaining)):
                continue
            if clipped < 0.64 * np.count_nonzero(np.asarray(alpha) >= 128):
                continue
            break
        else:
            continue
        shadow = Image.new("L", canvas.size)
        shadow.paste(alpha, (left + 9, top + 13))
        shadow = shadow.filter(ImageFilter.GaussianBlur(radius=10)).point(lambda px: round(px * 0.3))
        canvas.paste((18, 12, 8), (0, 0, *canvas.size), shadow)
        rgb = ImageEnhance.Brightness(patch.convert("RGB")).enhance(rng.uniform(0.8, 1.12))
        canvas.paste(rgb, (left, top), alpha)
        visible = [*remaining, mask]
        objects.append({"source": record["file"], "group": record["group"], "class": category,
                        "initial_visible_px": clipped})
    for row, mask in zip(objects, visible):
        x1, y1, x2, y2 = mask.getbbox()
        row["bbox_xyxy"] = [x1, y1, x2, y2]
        row["fraction_visible"] = int(np.count_nonzero(mask)) / row["initial_visible_px"]
    return canvas, objects


def labels(objects):
    rows = []
    for row in objects:
        x1, y1, x2, y2 = row["bbox_xyxy"]
        values = ((x1+x2) / (2*SIZE), (y1+y2) / (2*SIZE), (x2-x1) / SIZE, (y2-y1) / SIZE)
        rows.append(f'{CLASSES.index(row["class"])} ' + " ".join(f"{value:.8f}" for value in values))
    return "\n".join(rows) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("base", "out"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--source", type=Path, default=Path("var/datasets/fruits360-source"))
    parser.add_argument("--count", type=int, default=120)
    parser.add_argument("--seed", type=int, default=721)
    parser.add_argument("--focus", choices=CLASSES, help="Require repeated instances of this fruit")
    args = parser.parse_args()
    if args.count < 1:
        parser.error("--count must be positive")
    manifest = json.loads((args.source / "manifest.json").read_text())
    pool = {fruit: [] for fruit in CLASSES}
    val_groups = {row["group"] for row in manifest["images"] if row["split"] == "val"}
    for row in manifest["images"]:
        if row["split"] == "train" and row["class"] in pool:
            if row["group"] in val_groups:
                raise ValueError(f'Specimen group appears across splits: {row["group"]}')
            pool[row["class"]].append((row, cutout(args.source / row["file"])))
    if not all(pool.values()):
        raise ValueError("Missing training specimens for one or more classes")
    args.out.mkdir(parents=True, exist_ok=False)
    for child in ("images", "labels"):
        shutil.copytree(args.base / child, args.out / child, ignore=shutil.ignore_patterns("*.cache"))
    for source in args.base.glob("*.json"):
        shutil.copyfile(source, args.out / source.name)

    rng = random.Random(args.seed)
    records = []
    for _ in range(args.count * 10):
        image, boxes = compose(pool, rng, args.focus)
        if len({row["class"] for row in boxes}) < 2 or not any(row["fraction_visible"] < .82 for row in boxes):
            continue
        if args.focus and sum(row["class"] == args.focus for row in boxes) < 3:
            continue
        prefix = f"cluster_{args.focus}" if args.focus else "cluster"
        stem = f"{prefix}_{len(records):05d}"
        if (args.out / "images/train" / (stem + ".jpg")).exists():
            raise ValueError(f"Existing training image: {stem}.jpg")
        image.save(args.out / "images/train" / (stem + ".jpg"), quality=90)
        (args.out / "labels/train" / (stem + ".txt")).write_text(labels(boxes))
        records.append({"image": stem + ".jpg", "objects": boxes})
        if len(records) == args.count:
            break
    else:
        raise ValueError(f"Only generated {len(records)} usable scenes")
    source_name = f"cluster_{args.focus}_sources.json" if args.focus else "cluster_sources.json"
    (args.out / source_name).write_text(json.dumps({
        "seed": args.seed, "fruits360_revision": manifest["revision"], "images": records,
    }, indent=2) + "\n")
    (args.out / "data.yaml").write_text(
        f"path: {json.dumps(str(args.out.resolve()))}\n"
        + "\n".join((args.base / "data.yaml").read_text().splitlines()[1:]) + "\n"
    )
    instances = Counter(row["class"] for record in records for row in record["objects"])
    print(f"Added {len(records)} train-only clustered scenes: {dict(instances)}")


if __name__ == "__main__":
    main()
