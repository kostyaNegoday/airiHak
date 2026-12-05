"""Sample or merge reviewed COCO 2017 photos with apple, banana and orange."""
import argparse
import hashlib
import json
import random
import shutil
import subprocess
import zipfile
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PIL import Image, ImageDraw, ImageOps

SOURCE = "https://github.com/ultralytics/assets/releases/download/v0.0.0/coco2017labels.zip"
MAP = {46: 1, 47: 0, 49: 3}
SPLITS = ("train2017", "val2017")


def fetch(row, out):
    key, label = row["key"].split("/")
    target = out / "images" / key / f"{label}.jpg"
    target.parent.mkdir(parents=True, exist_ok=True)
    if not target.is_file():
        temp = target.with_suffix(".download")
        for host in ("https://images.cocodataset.org", "https://s3.amazonaws.com/images.cocodataset.org"):
            url = f"{host}/{key}/{label}.jpg"
            result = subprocess.run(["curl", "-fsSL", "--max-time", "20", url, "-o", str(temp)],
                                    capture_output=True)
            if result.returncode == 0:
                with Image.open(temp) as pic:
                    pic.verify()
                temp.replace(target)
                break
        else:
            row["missing"] = True
            return
    row["sha256"] = hashlib.sha256(target.read_bytes()).hexdigest()


def contact_sheet(rows, source, split, label):
    selected = [row for row in rows if row["key"].startswith(split + "/") and row["sampling_class"] == label and not row.get("missing")]
    if not selected:
        return
    tile_w, tile_h = 157, 125
    sheet = Image.new("RGB", (tile_w * 6, tile_h * ((len(selected)+5)//6)), "#f7f7f7")
    draw = ImageDraw.Draw(sheet)
    for idx, row in enumerate(selected):
        x, y = idx % 6 * tile_w, idx // 6 * tile_h
        with Image.open(source/"images"/(row["key"] + ".jpg")) as raw:
            pic = ImageOps.contain(raw.convert("RGB"), (tile_w - 6, tile_h - 21))
        overlay = ImageDraw.Draw(pic)
        for class_id, cx, cy, w, h in row["boxes"]:
            overlay.rectangle(((cx-w/2)*pic.width, (cy-h/2)*pic.height,
                               (cx+w/2)*pic.width, (cy+h/2)*pic.height),
                              outline=("red","yellow","green","orange")[class_id], width=2)
        sheet.paste(pic, (x, y))
        draw.text((x+3, y+tile_h-18), Path(row["key"]).name, fill="black")
    sheet.save(source / f"review-{split}-{label}.jpg", quality=89)


def candidates(args):
    chosen = []
    rng = random.Random(253)
    with zipfile.ZipFile(args.labels) as archive:
        for split in SPLITS:
            buckets = defaultdict(list)
            candidates = {}
            for entry in sorted(archive.namelist()):
                if f"/labels/{split}/" not in entry or not entry.endswith(".txt"):
                    continue
                try:
                    objects = [tuple(map(float, s.split())) for s in archive.read(entry).decode().splitlines() if s]
                except ValueError:
                    continue
                labels = [[MAP[int(category)], cx, cy, w, h] for category,cx,cy,w,h in objects if category in MAP]
                if not labels or max(box[3] * box[4] for box in labels) < .017:
                    continue
                key = f"{split}/{Path(entry).stem}"
                candidates[key] = labels
                for fruit in {label[0] for label in labels}:
                    buckets[fruit].append(key)
            seen = set()
            for fruit in (0, 1, 3):
                pool = [key for key in buckets[fruit] if key not in seen]
                count = args.train if split == "train2017" else args.val
                select = rng.sample(pool, min(count, len(pool)))
                seen.update(select)
                chosen.extend({"key": key, "sampling_class": fruit, "boxes": candidates[key],
                               "source": f"https://cocodataset.org/#explore?id={int(Path(key).name)}",
                               "image_url": f"https://images.cocodataset.org/{key}.jpg"}
                              for key in select)
    args.out.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(max_workers=10) as pool:
        list(pool.map(lambda row: fetch(row, args.out), chosen))
    for split in SPLITS:
        for label in (0, 1, 3):
            contact_sheet(chosen, args.out, split, label)
    (args.out/"candidates.json").write_text(json.dumps(chosen,indent=2)+"\n")
    print("Downloaded", sum(not row.get("missing") for row in chosen), "of", len(chosen))


def merge(args):
    args.out.mkdir(parents=True, exist_ok=False)
    args.holdout.mkdir(parents=True, exist_ok=False)
    for side in ("images","labels"):
        shutil.copytree(args.base/side,args.out/side,ignore=shutil.ignore_patterns("*.cache"))
        (args.holdout/side/"test").mkdir(parents=True)
    for manifest in args.base.glob("*manifest.json"):
        shutil.copyfile(manifest, args.out / manifest.name)
    allow = {line.strip() for line in args.review.read_text().splitlines() if line.strip() and not line.startswith("#")}
    replacements = json.loads(args.training_boxes.read_text()) if args.training_boxes else {}
    if any(not key.startswith("train2017/") for key in replacements):
        raise ValueError("Manual annotations are permitted only on COCO training images")
    allow.update(replacements)
    rows = json.loads((args.candidates/"candidates.json").read_text())
    selected = [row for row in rows if row["key"] in allow and not row.get("missing")]
    if len(selected) != len(allow):
        raise ValueError(f"{len(allow)-len(selected)} approved images are missing from the source")
    seen = set()
    for row in selected:
        source_split, stem = row["key"].split("/")
        root, split = (args.out, "train") if source_split == "train2017" else (args.holdout, "test")
        if row["sha256"] in seen:
            continue
        seen.add(row["sha256"])
        image = args.candidates/"images"/(row["key"]+".jpg")
        if correction := replacements.get(row["key"]):
            with Image.open(image) as raw:
                width, height = ImageOps.exif_transpose(raw).size
            row["boxes"] = []
            for class_id, x1, y1, x2, y2 in correction["xyxy"]:
                if class_id not in range(4) or not (0 <= x1 < x2 <= width and 0 <= y1 < y2 <= height):
                    raise ValueError(f"Invalid reviewed annotation for {row['key']}")
                row["boxes"].append([class_id, (x1+x2)/(2*width), (y1+y2)/(2*height),
                                     (x2-x1)/width, (y2-y1)/height])
            row["review_note"] = correction["note"]
        shutil.copyfile(image, root/"images"/split/f"coco_{stem}.jpg")
        (root/"labels"/split/f"coco_{stem}.txt").write_text("".join(
            " ".join((str(box[0]),*(f"{value:.8f}" for value in box[1:])))+"\n" for box in row["boxes"]
        ))
    manifest = {"labels": SOURCE, "manual_review": "Whole fruit only; removed ambiguous, sliced and printed fruit cases",
                "images": selected, "terms": "https://cocodataset.org/#termsofuse"}
    for out in (args.out,args.holdout):
        (out/"coco-source.json").write_text(json.dumps(manifest,indent=2)+"\n")
    (args.out/"data.yaml").write_text(f"path: {json.dumps(str(args.out.resolve()))}\n"
                                    + "\n".join((args.base/"data.yaml").read_text().splitlines()[1:])+"\n")
    print("Approved training photos:",sum(r["key"].startswith("train2017/") for r in selected))
    print("Approved validation photos:",sum(r["key"].startswith("val2017/") for r in selected))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="mode", required=True)
    fetcher = modes.add_parser("candidates")
    fetcher.add_argument("--labels",type=Path,required=True)
    fetcher.add_argument("--out",type=Path,required=True)
    fetcher.add_argument("--train",type=int,default=22)
    fetcher.add_argument("--val",type=int,default=12)
    merger = modes.add_parser("merge")
    for arg in ("base","candidates","review","out","holdout"):
        merger.add_argument(f"--{arg}",type=Path,required=True)
    merger.add_argument("--training-boxes", type=Path)
    args = parser.parse_args()
    (candidates if args.mode=="candidates" else merge)(args)


if __name__ == "__main__":
    main()
