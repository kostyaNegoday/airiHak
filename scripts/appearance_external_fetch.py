"""Fetch a manually reviewed, balanced Wikimedia Commons photo challenge set."""
from __future__ import annotations

import argparse
import hashlib
import html
import json
import re
import subprocess
import time
from pathlib import Path
from urllib.parse import quote, urlencode

API = "https://commons.wikimedia.org/w/api.php"
OUTPUT = Path("var/datasets/appearance-external")

# Labels were assigned from visible appearance after inspecting Commons previews.
# `visual_label` deliberately means visible condition, not safety or palatability.
SAMPLES = [
    ("apple", "degraded", "2009-11-25 (14) Apple.JPG", "Wrinkled, collapsed fruit surface with broad dark/mold-like lesions."),
    ("apple", "degraded", "Apfel Schimmel.jpg", "Dense visible white fungal growth over the fruit surface."),
    ("apple", "degraded", "Rotting apple.jpg", "Collapsed fruit with a large open decayed area and insect damage."),
    ("apple", "intact", "Apple-002.jpg", "Whole fruit with continuous skin and no visible major damage or growth."),
    ("apple", "intact", "Fresh red apple closeup.jpg", "Whole fruit with continuous skin and no visible major damage or growth."),
    ("apple", "intact", "Raw apple.JPG", "Whole fruit on tree with continuous skin and no visible major damage or growth."),
    ("banana", "degraded", "Banana anthracnose.jpg", "Single banana with broad dark lesion and visible pale fuzzy growth."),
    ("banana", "degraded", "Banana- Anthracnose, crown rot and sugarcane bud moth injury.jpg", "Bunch shows multiple deep dark lesions and damaged crowns; label is based on visible tissue damage, not yellow color."),
    ("banana", "degraded", "Rotting bananas in farm .jpg", "Discarded bunch with widespread blackened and collapsed areas."),
    ("banana", "intact", "FRESH BANANA IN GHANA.jpg", "Whole bunches with continuous peel and no visible major lesions or growth."),
    ("banana", "intact", "Fresh banana.jpg", "Whole bunch on plant with continuous peel and no visible major lesions or growth."),
    ("banana", "intact", "Igitoki cyo guteka.jpg", "Whole cooking bananas with continuous peel and no visible major lesions or growth."),
    ("orange", "degraded", "Citrus sinensis cubierta con moho 2013 000.JPG", "Single orange extensively covered by visible white/green fungal growth."),
    ("orange", "degraded", "MohoNaranja.JPG", "Single orange with extensive white fuzzy growth and damaged peel."),
    ("orange", "degraded", "Orange en décomposition sur fond blanc.jpg", "Single orange is severely shriveled, darkened, and structurally collapsed."),
    ("orange", "intact", "Fresh Oranges.jpg", "Several whole oranges with intact peel and no visible major lesions or growth."),
    ("orange", "intact", "Orange Fruit Close-up.jpg", "Whole orange with continuous peel and no visible major damage or growth."),
    ("orange", "intact", "Single Orange (Fruit).jpg", "Whole orange with continuous peel and no visible major damage or growth."),
]


def api_metadata(titles: list[str]) -> list[dict]:
    query = urlencode({"action": "query", "titles": "|".join("File:" + t for t in titles),
                       "prop": "imageinfo", "iiprop": "url|extmetadata", "iiurlwidth": "960",
                       "format": "json"})
    payload = subprocess.check_output([
        "curl", "-fsSL", "--retry", "4", "--max-time", "90",
        "-H", "User-Agent: AiriHak research bot", f"{API}?{query}",
    ])
    result = json.loads(payload)
    rows = {}
    for page in result.get("query", {}).get("pages", {}).values():
        if not page.get("imageinfo"):
            continue
        info = page["imageinfo"][0]
        ext = info.get("extmetadata", {})

        def value(key: str) -> str:
            text = ext.get(key, {}).get("value", "")
            return html.unescape(re.sub(r"<[^>]*>", " ", text)).replace("\n", " ").strip()

        rows[page["title"].removeprefix("File:")] = {
            "source_page_url": "https://commons.wikimedia.org/wiki/" + quote(page["title"], safe=":"),
            "source_file_url": info["url"], "inference_file_url": info.get("thumburl", info["url"]),
            "artist": value("Artist"),
            "license": value("LicenseShortName"), "license_url": value("LicenseUrl"),
            "description": value("ImageDescription"),
        }
    missing = sorted(set(titles) - rows.keys())
    if missing:
        raise RuntimeError(f"Commons metadata missing for: {missing}")
    return [rows[title] for title in titles]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=OUTPUT)
    args = parser.parse_args()
    titles = [row[2] for row in SAMPLES]
    metadata = api_metadata(titles)
    records = []
    for sample, source in zip(SAMPLES, metadata):
        fruit, condition, title, evidence = sample
        if not source["license"]:
            raise RuntimeError(f"No declared license for {title}")
        ext = Path(title).suffix.lower() or ".jpg"
        name = f"{fruit}-{condition}-{len(records)+1:02d}{ext}"
        target = args.out / "images" / name
        target.parent.mkdir(parents=True, exist_ok=True)
        if not target.is_file() or not target.stat().st_size:
            part = target.with_suffix(target.suffix + ".part")
            subprocess.run([
                "curl", "-fL", "--retry", "5", "--retry-all-errors", "--retry-delay", "2",
                "--max-time", "180", "-H", "User-Agent: AiriHak research bot",
                "-o", str(part), source["inference_file_url"],
            ], check=True)
            part.replace(target)
            time.sleep(1)
        source.update({"file": f"images/{name}", "sha256": hashlib.sha256(target.read_bytes()).hexdigest()})
        records.append({"fruit": fruit, "visual_label": condition, "reviewed_evidence": evidence,
                        "commons_title": title, **source})
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "manifest.json").write_text(json.dumps({
        "source": "Wikimedia Commons", "labeling": "manually visually reviewed; intact/degraded only",
        "review_protocol": "Degraded requires visible mold, major decay/putrefaction, soft-rot lesions or structural breakdown; color alone is not sufficient. Intact means no clearly visible major lesion, growth, or structural breakdown.",
        "food_safety_claim": False,
        "samples": records,
    }, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({"images": len(records), "path": str(args.out),
                      "counts": {f"{fruit}/{condition}": sum(r["fruit"] == fruit and r["visual_label"] == condition for r in records)
                                 for fruit in ("apple", "banana", "orange") for condition in ("intact", "degraded")}}, indent=2))


if __name__ == "__main__":
    main()
