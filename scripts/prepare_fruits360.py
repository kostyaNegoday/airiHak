"""Generate boxed training composites from labeled Fruits-360 capture groups."""
import argparse
import hashlib
import json
import random
import shutil
import zipfile
from collections import Counter
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageEnhance, ImageOps

CLASSES = ("apple", "banana", "pear", "orange")
SIZE = 512


def cutout(path: Path) -> Image.Image:
    with Image.open(path) as source:
        rgb = np.asarray(source.convert("RGB"))
    # The source repository isolates each specimen on white. Keep the primary
    # foreground component and fill its external contour, including pale spots.
    rough = (255 - rgb.min(axis=2) > 24).astype(np.uint8)
    rough = cv2.morphologyEx(rough, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
    contours, _ = cv2.findContours(rough, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not contours:
        raise ValueError(f"No foreground: {path}")
    contour = max(contours, key=cv2.contourArea)
    if cv2.contourArea(contour) < rgb.shape[0] * rgb.shape[1] * 0.08:
        raise ValueError(f"Unreliable foreground: {path}")
    alpha = np.zeros(rough.shape, dtype=np.uint8)
    cv2.drawContours(alpha, [contour], -1, 255, cv2.FILLED)
    x, y, w, h = cv2.boundingRect(contour)
    return Image.fromarray(np.dstack((rgb, alpha))[y:y+h, x:x+w])


def background_files(archive: Path):
    bins = {"train": [], "val": []}
    with zipfile.ZipFile(archive) as source:
        entries = set(source.namelist())
        for name in sorted(entries):
            if not name.startswith("coco128/images/") or not name.endswith(".jpg"):
                continue
            label = name.replace("/images/", "/labels/").removesuffix(".jpg") + ".txt"
            # Retain COCO backgrounds only when none of the known fruit targets is annotated.
            if label not in entries:
                continue
            ids = {int(row.split()[0]) for row in source.read(label).decode().splitlines() if row.strip()}
            if ids.intersection({46, 47, 49}):
                continue
            with source.open(name) as stream, Image.open(stream) as photo:
                image = ImageOps.fit(photo.convert("RGB"), (SIZE, SIZE))
            split = "val" if int(hashlib.sha256(name.encode()).hexdigest()[:4], 16) % 5 == 0 else "train"
            bins[split].append((name, image))
    if not all(bins.values()):
        raise ValueError("Both splits need a background pool")
    return bins


def make_scene(rng, np_rng, pool, backgrounds, negative):
    board = rng.random() < 0.65
    if board:
        tint = rng.choice([(166, 154, 138), (193, 184, 160), (108, 108, 109), (218, 210, 192),
                           (143, 126, 109), (124, 137, 128), (185, 185, 187)])
        light = np.linspace(rng.uniform(-21, 21), rng.uniform(-21, 21), SIZE)[None, :, None]
        noise = np_rng.normal(0, rng.uniform(1, 6), (SIZE, SIZE, 1))
        canvas = Image.fromarray(np.clip(np.array(tint) + light + noise, 0, 255).astype("uint8"))
        background = "procedural"
    else:
        background, image = rng.choice(backgrounds)
        canvas = image.copy()

    if negative:
        classes = ["negative"] * rng.randint(0, 3)
    else:
        count = rng.choices([1, 2, 3, 4], [40, 35, 18, 7])[0]
        classes = rng.choices(CLASSES, weights=[2, 2, 4, 2], k=count)
        if count < 4 and rng.random() < 0.3:
            classes.append("negative")
    placed = []
    objects = []
    for name in classes:
        record, original = rng.choice(pool[name])
        patch = original.rotate(rng.uniform(-180, 180), Image.Resampling.BICUBIC, expand=True)
        if (box := patch.getbbox()) is None:
            continue
        patch = patch.crop(box)
        if rng.random() < .5:
            patch = ImageOps.mirror(patch)
        patch.thumbnail((512, 512), Image.Resampling.LANCZOS)
        length = rng.randint(95, 335) if len(classes) == 1 else rng.randint(70, 235)
        w, h = (max(1, round(length * side / max(patch.size))) for side in patch.size)
        patch = patch.resize((w, h), Image.Resampling.LANCZOS)
        alpha = patch.getchannel("A")
        patch = ImageEnhance.Brightness(patch.convert("RGB")).enhance(rng.uniform(.72, 1.18))
        for _ in range(25):
            x, y = rng.randrange(SIZE - w + 1), rng.randrange(SIZE - h + 1)
            collision = any(x < right and x + w > left and y < bottom and y + h > top
                            for left, top, right, bottom in placed)
            if not collision:
                break
        else:
            continue
        canvas.paste(patch, (x, y), alpha)
        placed.append((x, y, x + w, y + h))
        bbox = [(x + w / 2) / SIZE, (y + h / 2) / SIZE, w / SIZE, h / SIZE]
        objects.append({"source": record["file"], "class": name, "bbox": bbox})
    return canvas, background, objects


def merge_case(root: Path, out: Path, split: str):
    for image in sorted((root / "images" / split).iterdir()):
        if image.suffix.lower() not in {".jpg", ".jpeg", ".png"}:
            continue
        label = root / "labels" / split / f"{image.stem}.txt"
        if not label.is_file():
            raise ValueError(f"Missing annotation for {image}")
        shutil.copyfile(image, out / "images" / split / f"case_{image.name}")
        shutil.copyfile(label, out / "labels" / split / f"case_{label.name}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=Path("var/datasets/fruits360-source"))
    parser.add_argument("--backgrounds", type=Path, default=Path("var/datasets/coco128.zip"))
    parser.add_argument("--case", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--train", type=int, default=400)
    parser.add_argument("--val", type=int, default=80)
    parser.add_argument("--seed", type=int, default=1234)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    source = json.loads((args.source / "manifest.json").read_text())
    backgrounds = background_files(args.backgrounds)
    report = {}
    manifest = []
    for split, size in (("train", args.train), ("val", args.val)):
        select = [row for row in source["images"] if row["split"] == split]
        pool = {key: [] for key in (*CLASSES, "negative")}
        for row in select:
            pool[row["class"]].append((row, cutout(args.source / row["file"])))
        for suffix in ("images", "labels"):
            (args.out / suffix / split).mkdir(parents=True)
        rng = random.Random(args.seed + (0 if split == "train" else 71))
        np_rng = np.random.default_rng(args.seed + (0 if split == "train" else 71))
        counts = Counter()
        for index in range(size):
            negative = index % 5 == 0
            image, background, objects = make_scene(rng, np_rng, pool, backgrounds[split], negative)
            stem = f"synthetic_{index:05d}"
            image.save(args.out / "images" / split / f"{stem}.jpg", quality=91)
            labels = []
            for obj in objects:
                name = obj["class"]
                if name in CLASSES:
                    counts[name] += 1
                    labels.append(f"{CLASSES.index(name)} " + " ".join(f"{p:.6f}" for p in obj["bbox"]))
            (args.out / "labels" / split / f"{stem}.txt").write_text("".join(line + "\n" for line in labels))
            manifest.append({"image": f"images/{split}/{stem}.jpg", "background": background,
                             "objects": objects, "negative": not labels})
        if args.case:
            merge_case(args.case, args.out, split)
        report[split] = {"synthetic_images": size, "synthetic_instances": dict(counts),
                         "synthetic_negative_images": sum(row["negative"] for row in manifest if f"/{split}/" in row["image"]),
                         "total_images": len(list((args.out / "images" / split).iterdir())),
                         "source_groups": sorted({row["group"] for row in select})}
    data = f"path: {json.dumps(str(args.out.resolve()))}\ntrain: images/train\nval: images/val\nnames:\n"
    data += "".join(f"  {index}: {name}\n" for index, name in enumerate(CLASSES))
    (args.out / "data.yaml").write_text(data)
    synthetic_data = data.replace("val: images/val", "val: synthetic-val.txt")
    (args.out / "synthetic-val.yaml").write_text(synthetic_data)
    (args.out / "synthetic-val.txt").write_text("".join(
        "./" + row["image"] + "\n" for row in manifest if row["image"].startswith("images/val/")
    ))
    if args.case:
        (args.out / "case-val.yaml").write_text(data.replace("val: images/val", "val: case-val.txt"))
        (args.out / "case-val.txt").write_text("".join(
            f"./images/val/{file.name}\n" for file in sorted((args.out / "images/val").glob("case_*"))
        ))
    (args.out / "manifest.json").write_text(json.dumps({
        "fruits360_revision": source["revision"], "background_archive_sha256": hashlib.sha256(args.backgrounds.read_bytes()).hexdigest(),
        "seed": args.seed, "case": str(args.case) if args.case else None, "images": manifest,
    }, ensure_ascii=False, indent=2) + "\n")
    (args.out / "summary.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
