"""Fetch a deterministic, bounded sample from the public CC0 Kaggle freshness set."""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import quote, urlencode

BASE = "https://www.kaggle.com/api/v1"
OWNER = "user2036"
DATASET = "fruit-freshness-dataset-v1"
VERSION = 2
FOLDERS = {
    ("apple", "fresh"): "apple",
    ("banana", "fresh"): "banana",
    ("orange", "fresh"): "orange",
    ("apple", "rotten"): "rottenapples",
    ("banana", "rotten"): "rottenbanana",
    ("orange", "rotten"): "rottenoranges",
}


def curl(url: str, output: Path | None = None) -> bytes:
    command = ["curl", "-fsSL", "--retry", "3", "--max-time", "180"]
    if output is None:
        return subprocess.check_output([*command, url])
    output.parent.mkdir(parents=True, exist_ok=True)
    if output.is_file() and output.stat().st_size:
        return b""
    temp = output.with_suffix(output.suffix + ".part")
    subprocess.run([*command, "-o", str(temp), url], check=True)
    temp.replace(output)
    return b""


def list_files(cache: Path) -> list[dict]:
    if cache.is_file():
        return json.loads(cache.read_text())
    token = ""
    files = []
    seen_tokens = set()
    page = 0
    while True:
        query = {"datasetVersionNumber": str(VERSION), "pageSize": "200"}
        if token:
            query["pageToken"] = token
        payload = json.loads(curl(
            f"{BASE}/datasets/list/{OWNER}/{DATASET}?{urlencode(query)}"))
        files.extend(payload.get("datasetFiles", []))
        page += 1
        if page % 20 == 0:
            print(f"Listed {page} pages / {len(files)} files", flush=True)
        token = payload.get("nextPageToken", "")
        if not token:
            break
        if token in seen_tokens:
            raise RuntimeError("Kaggle repeated a pagination token")
        seen_tokens.add(token)
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_text(json.dumps(files, ensure_ascii=False))
    print(f"Cached {len(files)} Kaggle file records from {page} pages at {cache}", flush=True)
    return files


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("var/datasets/appearance/subset"))
    parser.add_argument("--per-folder", type=int, default=40,
                        help="maximum images from each train/test x fruit/state folder")
    parser.add_argument("--seed", type=int, default=1927)
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--file-list", type=Path, default=Path("var/datasets/appearance/kaggle-files-v2.json"))
    args = parser.parse_args()
    if args.per_folder < 1:
        parser.error("--per-folder must be positive")

    files = list_files(args.file_list)
    choices: dict[tuple[str, str, str], list[dict]] = {}
    for row in files:
        path = row.get("name", "")
        parts = path.split("/")
        if len(parts) != 3 or parts[0] not in {"train", "test"}:
            continue
        for (fruit, state), folder in FOLDERS.items():
            if parts[1] == folder:
                choices.setdefault((parts[0], fruit, state), []).append(row)
    expected = {(split, fruit, state) for split in ("train", "test")
                for fruit in ("apple", "banana", "orange")
                for state in ("fresh", "rotten")}
    missing = expected - choices.keys()
    if missing:
        raise RuntimeError(f"Missing expected classes in Kaggle file list: {sorted(missing)}")

    manifest = []
    for key in sorted(choices):
        rows = choices[key]
        rows.sort(key=lambda row: hashlib.sha256(
            f"{args.seed}:{row['name']}".encode()).digest())
        manifest.extend({**row, "split": key[0], "fruit": key[1], "state": key[2]}
                        for row in rows[:args.per_folder])

    def download(row: dict) -> dict:
        remote = row["name"]
        target = args.out / row["split"] / row["fruit"] / row["state"] / Path(remote).name
        url = (f"{BASE}/datasets/download/{OWNER}/{DATASET}?datasetVersionNumber={VERSION}"
               f"&fileName={quote(remote, safe='/')}")
        curl(url, target)
        row["local"] = str(target)
        row["sha256"] = hashlib.sha256(target.read_bytes()).hexdigest()
        return row

    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        done = list(pool.map(download, manifest))
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "manifest.json").write_text(json.dumps({
        "source": f"{OWNER}/{DATASET}", "version": VERSION,
        "license": "CC0: Public Domain", "seed": args.seed,
        "per_folder_limit": args.per_folder, "provider_split": "train/test",
        "files": done,
    }, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({"files": len(done), "groups": len(choices), "path": str(args.out)}, indent=2))


if __name__ == "__main__":
    main()
