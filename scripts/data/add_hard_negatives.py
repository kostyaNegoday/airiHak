"""Add manually reviewed Commons hard negatives and a limited orchard supplement."""
import argparse
import html
import json
import re
import shutil
from pathlib import Path
from urllib.parse import urlparse

import httpx
from PIL import Image, ImageOps

# These training images are explicitly disjoint from prepare_field_holdout.py.
COMMONS = (
    "4724Banana textures Sliced bananas 17.jpg",
    "4724Banana textures Sliced bananas 05.jpg",
    "USDA 2026 Orange slice.png",
    "Freeze-dried orange slices.jpg",
    "Yogurt-coated dehydrated orange slices.jpg",
    "Dried apple slices.jpg",
    "Liat Portal for Foodie Disorder - Sliced Red Apple.jpg",
    "Wax fruit and artificial flowers at Liverpool Polanco.jpg",
    "Artificial fruit.JPG",
    "Artificial flowers and fruit - Museo Diocesano (Genoa)- DSC01313.JPG",
)


def field(meta, key):
    return html.unescape(re.sub(r"<[^>]*>", "", meta.get(key, {}).get("value", "")))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", required=True, type=Path)
    parser.add_argument("--orchard", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--download", required=True, type=Path)
    parser.add_argument("--exclude", action="append", default=[])
    args = parser.parse_args()
    args.download.mkdir(parents=True, exist_ok=True)
    titles = [title for title in COMMONS if title not in args.exclude]
    with httpx.Client(timeout=35, headers={"User-Agent": "AiriHak fruit detection education project (GitHub kostyaNegoday/airiHak)"}) as client:
        response = client.get("https://commons.wikimedia.org/w/api.php", params={
            "action": "query", "titles": "|".join(f"File:{title}" for title in titles),
            "prop": "imageinfo", "iiprop": "url|extmetadata", "iiurlwidth": 640, "format": "json",
        })
        response.raise_for_status()
        pages = sorted(response.json()["query"]["pages"].values(), key=lambda page: page["title"])
        records = []
        for page in pages:
            if "imageinfo" not in page:
                raise ValueError(f"No Commons image metadata for {page['title']}")
            info = page["imageinfo"][0]
            meta = info["extmetadata"]
            license_name = field(meta, "LicenseShortName")
            if not any(flag in license_name.upper() for flag in ("CC0", "CC BY", "PUBLIC DOMAIN")):
                print("Skipping license:", page["title"], license_name)
                continue
            url = info.get("thumburl", info["url"])
            if urlparse(url).hostname not in {"upload.wikimedia.org", "thumb.wikimedia.org"}:
                raise ValueError("Unexpected Commons download host")
            path = args.download / f"commons_{page['pageid']}.jpg"
            if not path.is_file():
                image_response = client.get(url)
                image_response.raise_for_status()
                from io import BytesIO
                with Image.open(BytesIO(image_response.content)) as original:
                    image = ImageOps.exif_transpose(original).convert("RGB")
                    image.thumbnail((800, 800))
                    image.save(path, quality=91)
            records.append({"title": page["title"], "source": info["descriptionurl"],
                            "license": license_name, "license_url": field(meta, "LicenseUrl"),
                            "artist": field(meta, "Artist"), "image": path.name})
    args.out.mkdir(parents=True, exist_ok=False)
    for side in ("images", "labels"):
        shutil.copytree(args.base / side, args.out / side, ignore=shutil.ignore_patterns("*.cache"))
    orchard = json.loads((args.orchard / "pear640_manifest.json").read_text())
    groups = {}
    for row in orchard["records"]:
        if row["split"] == "train":
            groups.setdefault(row["group"], row)
    for row in groups.values():
        stem = "pear640_" + Path(row["image"]).stem
        shutil.copyfile(args.orchard / "images/train" / f"{stem}.jpg", args.out / "images/train" / f"{stem}.jpg")
        shutil.copyfile(args.orchard / "labels/train" / f"{stem}.txt", args.out / "labels/train" / f"{stem}.txt")
    for record in records:
        name = record["image"]
        shutil.copyfile(args.download / name, args.out / "images/train" / name)
        (args.out / "labels/train" / Path(name).with_suffix(".txt")).write_text("")
    (args.out / "data.yaml").write_text(
        f"path: {json.dumps(str(args.out.resolve()))}\n" + "\n".join((args.base / "data.yaml").read_text().splitlines()[1:]) + "\n"
    )
    (args.out / "negative_manifest.json").write_text(json.dumps(records, ensure_ascii=False, indent=2) + "\n")
    print(f"Added {len(records)} Commons negatives and {len(groups)} orchard tiles to train.")


if __name__ == "__main__":
    main()
