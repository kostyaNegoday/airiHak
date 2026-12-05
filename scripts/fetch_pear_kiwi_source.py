"""Download only pear and kiwi from version 8 of the Images.cv upstream source."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import io
from pathlib import Path
import re
import struct
import zipfile

import httpx

from scripts.fetch_banana_mendeley_test import decode_member

SOURCE = (
    "https://www.kaggle.com/api/v1/datasets/download/"
    "kritikseth/fruit-and-vegetable-image-recognition?datasetVersionNumber=8"
)
MEMBER = re.compile(r"(train|test|validation)/(pear|kiwi)/Image_\d+\.(jpeg|jpg|png|webp)", re.IGNORECASE)
NEGATIVE_SAMPLE_CLASSES = ("apple", "banana", "orange", "lemon")
CONTENT_RANGE = re.compile(r"bytes (\d+)-(\d+)/(\d+)")


def read_range(client, url, request_range, maximum):
    with client.stream("GET", url, headers={"Range": request_range}) as response:
        match = CONTENT_RANGE.fullmatch(response.headers.get("Content-Range", ""))
        if response.status_code != 206 or not match:
            raise ValueError(f"Archive server did not honor range {request_range}")
        start, end, size = map(int, match.groups())
        length = end - start + 1
        if not 0 < length <= maximum:
            raise ValueError(f"Out-of-budget archive response for {request_range}")
        data = bytearray()
        for chunk in response.iter_bytes():
            data.extend(chunk)
            if len(data) > length:
                raise ValueError(f"Oversized archive response for {request_range}")
        if len(data) != length:
            raise ValueError(f"Incomplete archive response for {request_range}")
        return bytes(data), (start, end, size), response.url


def fetch(out, list_only, hard_negative_sample=False):
    with httpx.Client(follow_redirects=True, timeout=25) as client:
        tail, (offset, end, size), signed_url = read_range(
            client, SOURCE, "bytes=-1048576", 1048576,
        )
        if signed_url.host != "storage.googleapis.com" or end != size - 1:
            raise ValueError("Unexpected upstream archive response")
        with zipfile.ZipFile(io.BytesIO(tail)) as archive:
            entries = sorted(archive.infolist(), key=lambda item: item.filename)
        if hard_negative_sample:
            items = []
            for name in NEGATIVE_SAMPLE_CLASSES:
                pattern = re.compile(rf"train/{name}/Image_\d+\.(jpeg|jpg|png|webp)", re.IGNORECASE)
                items.extend([item for item in entries if pattern.fullmatch(item.filename)][:20])
        else:
            items = [item for item in entries if MEMBER.fullmatch(item.filename)]
        size_limit = 125_000_000
        if (not items or len({i.filename for i in items}) != len(items)
                or sum(i.compress_size for i in items) > size_limit
                or sum(i.file_size for i in items) > size_limit):
            raise ValueError("Unexpected archive inventory or size")
        if list_only:
            print(f"{len(items)} selected upstream files")
            return

        def read(start, end):
            for _ in range(3):
                try:
                    data, actual, _ = read_range(client, signed_url, f"bytes={start}-{end}", end-start+1)
                    if actual == (start, end, size):
                        return data
                except (httpx.HTTPError, ValueError):
                    continue
            raise ValueError(f"Could not read archive bytes {start}-{end}")

        def extract(item):
            start = offset + item.header_offset
            header = read(start, start+29)
            if header[:4] != b"PK\x03\x04":
                raise ValueError("Invalid archive member header")
            name_length, extra_length = struct.unpack_from("<HH", header, 26)
            start += 30 + name_length + extra_length
            data = decode_member(read(start, start+item.compress_size-1), item)
            path = out / item.filename
            if not path.parent.resolve().is_relative_to(out.resolve()) or path.is_symlink():
                raise ValueError("Output path leaves the dataset folder")
            path.parent.mkdir(parents=True, exist_ok=True)
            if path.exists():
                if path.read_bytes() != data:
                    raise ValueError(f"Existing file differs: {item.filename}")
                return
            with path.open("xb") as file:
                file.write(data)

        with ThreadPoolExecutor(max_workers=8) as pool:
            list(pool.map(extract, items))
        print(f"Verified {len(items)} upstream files in {out}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("var/datasets/imagescv-pear/original-v8"))
    parser.add_argument("--list-only", action="store_true", help="Inspect the ZIP directory without extracting files")
    parser.add_argument("--hard-negative-sample", action="store_true",
                        help="Fetch the first 20 train images from each hard-negative source class")
    args = parser.parse_args()
    fetch(args.out, args.list_only, args.hard_negative_sample)


if __name__ == "__main__":
    main()
