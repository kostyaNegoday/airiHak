"""Combine the mixed corpus with separately reviewed, whole pears in ordinary photos."""
import argparse
import csv
import hashlib
import json
import shutil
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("base", "real-pears", "out"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--holdout", type=Path, action="append", default=[])
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    for child in ("images", "labels"):
        shutil.copytree(args.base / child, args.out / child, ignore=shutil.ignore_patterns("*.cache"))
    with (args.real_pears / "manifest.csv").open(newline="") as stream:
        manifest = list(csv.DictReader(stream))
    forbidden = set()
    for holdout in args.holdout:
        for path in (holdout / "images").rglob("*"):
            if path.suffix.lower() in {".jpg", ".jpeg", ".png"}:
                forbidden.add(hashlib.sha256(path.read_bytes()).hexdigest())
    records = []
    for row in manifest:
        if row["split"] != "train":
            raise ValueError(f"Refusing non-training row {row['image_id']}")
        image = args.real_pears / row["relative_path"]
        annotation = args.real_pears / row["label_path"]
        digest = hashlib.sha256(image.read_bytes()).hexdigest()
        if digest in forbidden:
            raise ValueError(f"Cross-split duplicate {row['image_id']}")
        if not annotation.is_file() or not annotation.stat().st_size:
            raise ValueError(f"No reviewed pear annotation for {row['image_id']}")
        name = f"commons_pear_{image.stem}"
        shutil.copyfile(image, args.out / "images/train" / (name + image.suffix))
        shutil.copyfile(annotation, args.out / "labels/train" / (name + ".txt"))
        records.append({"image": name + image.suffix, "sha256": digest, "source": row})
    (args.out / "real_pear_sources.json").write_text(json.dumps(records, ensure_ascii=False, indent=2)+"\n")
    (args.out / "data.yaml").write_text(f"path: {json.dumps(str(args.out.resolve()))}\n"
                                    + "\n".join((args.base / "data.yaml").read_text().splitlines()[1:]) + "\n")
    print(f"Added {len(records)} reviewed real pear photos from {len({r['source']['group_id'] for r in records})} groups")


if __name__ == "__main__":
    main()
