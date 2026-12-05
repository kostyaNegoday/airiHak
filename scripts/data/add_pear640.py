"""Add selectively sampled Pear640 orchard tiles to train; keep whole source frames held out."""
import argparse
import hashlib
import json
import random
import shutil
import zipfile
from collections import defaultdict
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", required=True, type=Path)
    parser.add_argument("--base", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--holdout", required=True, type=Path)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    args.holdout.mkdir(parents=True, exist_ok=False)
    for side in ("images", "labels"):
        shutil.copytree(args.base / side, args.out / side, ignore=shutil.ignore_patterns("*.cache"))
        (args.holdout / side / "test").mkdir(parents=True)
    records = []
    with zipfile.ZipFile(args.archive) as source:
        entries = set(source.namelist())
        groups = defaultdict(list)
        for label in sorted(entry for entry in entries if entry.startswith("labels/") and entry.endswith(".txt")):
            stem = Path(label).stem
            image = f"images/{stem}.jpg"
            if image in entries:
                groups[stem.rsplit("_", 1)[0]].append((stem, image, label))
        group_ids = sorted(groups)
        if len(group_ids) < 8:
            raise ValueError(f"Too few distinct orchard capture groups: {len(group_ids)}")
        rng = random.Random(1234)
        rng.shuffle(group_ids)
        holdout = set(group_ids[:max(3, len(group_ids) // 5)])
        for group in group_ids:
            split = "test" if group in holdout else "train"
            root = args.holdout if split == "test" else args.out
            tiles = groups[group]
            for stem, image, label in rng.sample(tiles, min(5, len(tiles))):
                boxes = []
                for row in source.read(label).decode().splitlines():
                    if not row.strip():
                        continue
                    idx, x, y, w, h = row.split()
                    if idx != "0":
                        raise ValueError(f"Unexpected orchard class {idx}")
                    x, y, w, h = map(float, (x, y, w, h))
                    # Clip boxes at image edges; exclude invalid source rows.
                    left, top = max(0, x-w/2), max(0, y-h/2)
                    right, bottom = min(1, x+w/2), min(1, y+h/2)
                    if left < right and top < bottom:
                        coords = [(left+right)/2, (top+bottom)/2, right-left, bottom-top]
                        boxes.append("2 " + " ".join(f"{n:.6f}" for n in coords))
                if not boxes:
                    continue
                (root / "images" / split / f"pear640_{stem}.jpg").write_bytes(source.read(image))
                (root / "labels" / split / f"pear640_{stem}.txt").write_text("\n".join(boxes) + "\n")
                records.append({"group": group, "image": image, "split": split, "instances": len(boxes)})
    dataset_yaml = (args.base / "data.yaml").read_text().splitlines()
    (args.out / "data.yaml").write_text(
        f"path: {json.dumps(str(args.out.resolve()))}\n" + "\n".join(dataset_yaml[1:]) + "\n"
    )
    manifest = {"archive_sha256": hashlib.sha256(args.archive.read_bytes()).hexdigest(),
                "source": "https://www.kaggle.com/datasets/projectlzp201910094/pear640", "records": records}
    for path in (args.out, args.holdout):
        (path / "pear640_manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    for split in ("train", "test"):
        rows = [row for row in records if row["split"] == split]
        print(split, len(rows), "tiles", len({r["group"] for r in rows}), "source photos",
              sum(r["instances"] for r in rows), "pear instances")


if __name__ == "__main__":
    main()
