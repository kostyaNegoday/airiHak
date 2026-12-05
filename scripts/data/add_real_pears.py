"""Combine the mixed corpus with reviewed whole-pear photos and optional negatives."""

import argparse
import csv
import hashlib
import json
import shutil
from pathlib import Path
from urllib.parse import unquote, urlsplit

IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png"}


def read_manifest(corpus):
    with (corpus / "manifest.csv").open(newline="") as stream:
        return list(csv.DictReader(stream))


def source_key(url):
    location = urlsplit(url)
    return (location.netloc.lower(), unquote(location.path).replace(" ", "_"))


def image_digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def reviewed_rows(corpus, prefix, negative, used_digests, used_sources):
    for row in read_manifest(corpus):
        image_id = row["image_id"]
        if row["split"] != "train":
            raise ValueError(f"Refusing non-training row {image_id}")
        image = corpus / row["relative_path"]
        annotation = corpus / row["label_path"]
        digest = image_digest(image)
        source = source_key(row["source_page_url"])
        if digest != row["sha256"]:
            raise ValueError(f"Image hash changed for {image_id}")
        if digest in used_digests or source in used_sources:
            raise ValueError(f"Duplicate image or source: {image_id}")
        used_digests.add(digest)
        used_sources.add(source)
        labels = annotation.read_text().splitlines()
        if negative and labels:
            raise ValueError(f"Expected an empty annotation for {image_id}")
        if not negative and (not labels or any(label.split()[0:1] != ["2"] for label in labels)):
            raise ValueError(f"Expected only reviewed pear annotations for {image_id}")
        name = f"{prefix}_{image.stem}"
        yield image, annotation, name, {"image": name + image.suffix, "sha256": digest, "source": row}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("base", "real-pears", "out"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--negative-train", type=Path)
    parser.add_argument("--holdout", type=Path, action="append", default=[])
    args = parser.parse_args()
    used_digests = {
        image_digest(path)
        for corpus in [args.base, *args.holdout]
        for path in (corpus / "images").rglob("*")
        if path.is_file() and path.suffix.lower() in IMAGE_SUFFIXES
    }
    used_sources = {
        source_key(row["source_page_url"])
        for corpus in args.holdout
        if (corpus / "manifest.csv").is_file()
        for row in read_manifest(corpus)
        if row.get("source_page_url")
    }
    old_negatives = args.base / "negative_manifest.json"
    if old_negatives.is_file():
        used_sources.update(source_key(row["source"]) for row in json.loads(old_negatives.read_text()))

    pears = list(reviewed_rows(args.real_pears, "commons_pear", False, used_digests, used_sources))
    negatives = []
    if args.negative_train:
        negatives = list(
            reviewed_rows(args.negative_train, "commons_negative", True, used_digests, used_sources)
        )
    args.out.mkdir(parents=True, exist_ok=False)
    for child in ("images", "labels"):
        shutil.copytree(args.base / child, args.out / child, ignore=shutil.ignore_patterns("*.cache"))
    for metadata in args.base.glob("*.json"):
        shutil.copyfile(metadata, args.out / metadata.name)
    for image, annotation, name, _ in pears + negatives:
        shutil.copyfile(image, args.out / "images/train" / (name + image.suffix))
        shutil.copyfile(annotation, args.out / "labels/train" / (name + ".txt"))
    for filename, rows in (("real_pear_sources.json", pears), ("real_negative_sources.json", negatives)):
        (args.out / filename).write_text(
            json.dumps([record for *_, record in rows], ensure_ascii=False, indent=2) + "\n"
        )
    (args.out / "data.yaml").write_text(
        f"path: {json.dumps(str(args.out.resolve()))}\n"
        + "\n".join((args.base / "data.yaml").read_text().splitlines()[1:])
        + "\n"
    )
    print(f"Added {len(pears)} reviewed whole-pear photos and {len(negatives)} hard negative photos")


if __name__ == "__main__":
    main()
