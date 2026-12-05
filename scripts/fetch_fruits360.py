"""Fetch bounded, commit-pinned capture groups from Fruits-360 original-size."""
import argparse
import json
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import quote

REPO = "fruits-360/fruits-360-original-size"
GROUPS = {
    "train": {
        "apple": ("Apple 5", "Apple 6", "Apple 10", "Apple Braeburn 1", "apple_granny_smith_1"),
        "banana": ("Banana 2", "Banana 3"),
        "pear": ("Pear 1", "Pear 3", "Pear 5", "Pear 6", "Pear 10"),
        "orange": ("Orange 2", "Orange 3", "Orange 4"),
        "negative": ("Orange peeled 1", "Carrot 1", "Pepper Orange 2"),
    },
    "val": {
        "apple": ("Apple 12", "apple_golden_1"),
        "banana": ("Banana 4",),
        "pear": ("Pear 8", "Pear 11"),
        "orange": ("Orange 5",),
        "negative": ("Tomato Cherry Orange 1",),
    },
}


def api(route: str):
    return json.loads(subprocess.check_output(["gh", "api", f"repos/{REPO}/{route}"]))


def fetch(url: str, target: Path) -> None:
    if target.is_file() and target.stat().st_size:
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    part = target.with_suffix(".download")
    subprocess.run(["curl", "-fsSL", "--retry", "2", "--max-time", "50",
                    "-o", str(part), url], check=True)
    part.replace(target)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("var/datasets/fruits360-source"))
    parser.add_argument("--per-group", type=int, default=12)
    parser.add_argument("--revision", default="main")
    args = parser.parse_args()
    if args.per_group < 1:
        parser.error("--per-group must be positive")
    revision = api(f"commits/{args.revision}")["sha"]

    def group_entries(job):
        split, label, name = job
        entries = api(f"contents/Training/{quote(name)}?ref={revision}")
        images = sorted(
            (item for item in entries if item["name"].lower().endswith((".jpg", ".jpeg", ".png"))),
            key=lambda item: item["name"],
        )
        if not images:
            raise RuntimeError(f"No images in {name}")
        count = min(len(images), args.per_group)
        return [
            {
                "file": f"{split}/{label}/{name}/{item['name']}",
                "group": name, "class": label, "split": split, "url": item["download_url"],
            }
            for item in (images[i * len(images) // count] for i in range(count))
        ]

    jobs = [(split, label, name) for split, labels in GROUPS.items()
            for label, names in labels.items() for name in names]
    with ThreadPoolExecutor(max_workers=12) as pool:
        records = [row for group in pool.map(group_entries, jobs) for row in group]
        list(pool.map(lambda row: fetch(row["url"], args.out / row["file"]), records))
    (args.out / "manifest.json").write_text(json.dumps({
        "repository": REPO, "revision": revision, "images": records,
    }, ensure_ascii=False, indent=2) + "\n")
    print(f"Downloaded {len(records)} photos using revision {revision}")


if __name__ == "__main__":
    main()
