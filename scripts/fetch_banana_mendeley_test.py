"""Fetch Mendeley v2 declared test members through bounded HTTP byte ranges."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import io
from pathlib import Path
import re
import struct
import tempfile
import threading
import urllib.request
import zipfile
import zlib

ARCHIVE_URL = (
    'https://prod-dcd-datasets-public-files-eu-west-1.s3.eu-west-1.amazonaws.com/'
    '4ba3a996-876a-42c1-a8db-d0474f9591cc'
)
ARCHIVE_SIZE = 1_955_860_652
TAIL_SIZE = 1_048_576
MAX_TRANSFER = 250_000_000
MAX_FILE = 16_000_000
MAX_OUTPUT = 250_000_000
MEMBER = re.compile(
    r'BANANA_DATASET/(?:(?:images/test/[A-Za-z0-9_-]+\.jpg)|'
    r'(?:labels/test/[A-Za-z0-9_-]+\.txt))\Z'
)


class RangeReader:
    def __init__(self):
        self.transferred = 0
        self.lock = threading.Lock()

    def read(self, start, end):
        if not 0 <= start <= end < ARCHIVE_SIZE:
            raise ValueError('Invalid archive byte range')
        length = end - start + 1
        with self.lock:
            if self.transferred + length > MAX_TRANSFER:
                raise ValueError('Transfer budget exceeded')
            self.transferred += length
        request = urllib.request.Request(
            ARCHIVE_URL, headers={'Range': f'bytes={start}-{end}'}
        )
        with urllib.request.urlopen(request, timeout=40) as response:
            expected_range = f'bytes {start}-{end}/{ARCHIVE_SIZE}'
            if (response.status != 206
                    or response.headers.get('Content-Range') != expected_range
                    or response.geturl() != ARCHIVE_URL):
                raise ValueError('Unexpected HTTP range response or redirect')
            body = response.read(length + 1)
            if len(body) != length:
                raise ValueError('Incorrect HTTP range length')
            return body


def decode_member(raw, info):
    if info.compress_type == zipfile.ZIP_STORED:
        body = raw
    elif info.compress_type == zipfile.ZIP_DEFLATED:
        decoder = zlib.decompressobj(-15)
        body = decoder.decompress(raw, info.file_size + 1)
        if (not decoder.eof or decoder.unconsumed_tail or decoder.unused_data
                or len(body) > info.file_size):
            raise ValueError(f'Invalid or oversized compressed member: {info.filename}')
    else:
        raise ValueError('Unsupported compression method')
    if len(body) != info.file_size or zlib.crc32(body) & 0xffffffff != info.CRC:
        raise ValueError(f'ZIP length or CRC mismatch: {info.filename}')
    return body


def write_member(root, name, body):
    if not MEMBER.fullmatch(name):
        raise ValueError('Unsafe archive member path')
    destination = root / name
    if not destination.parent.resolve().is_relative_to(root.resolve()):
        raise ValueError('Output parent escapes destination')
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.is_symlink():
        raise ValueError('Refusing symlink destination')
    if destination.exists():
        if (not destination.is_file() or destination.stat().st_size != len(body)
                or destination.read_bytes() != body):
            raise ValueError(f'Existing output differs: {destination}')
        return
    # Publish a complete file atomically, without replacing an existing destination.
    with tempfile.NamedTemporaryFile(dir=destination.parent, delete=False) as stream:
        temporary = Path(stream.name)
        stream.write(body)
    try:
        destination.hardlink_to(temporary)
    finally:
        temporary.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, default=Path('var/datasets/mendeley-banana-v2'))
    args = parser.parse_args()
    reader = RangeReader()
    offset = ARCHIVE_SIZE - TAIL_SIZE
    tail = reader.read(offset, ARCHIVE_SIZE - 1)
    with zipfile.ZipFile(io.BytesIO(tail)) as archive:
        items = [item for item in archive.infolist() if MEMBER.fullmatch(item.filename)]
    if len(items) != 136 or len({item.filename for item in items}) != len(items):
        raise ValueError('Unexpected test member inventory')
    if (any(not 0 < item.compress_size <= MAX_FILE or not 0 <= item.file_size <= MAX_FILE
            or item.flag_bits & 1 for item in items)
            or sum(item.file_size for item in items) > MAX_OUTPUT
            or sum(item.compress_size + 30 for item in items) + TAIL_SIZE > MAX_TRANSFER):
        raise ValueError('Archive members exceed limits or are encrypted')

    def extract(info):
        start = info.header_offset + offset
        header = reader.read(start, start + 29)
        if header[:4] != b'PK\x03\x04':
            raise ValueError('Invalid local ZIP header')
        method = struct.unpack_from('<H', header, 8)[0]
        name_length, extra_length = struct.unpack_from('<HH', header, 26)
        if method != info.compress_type:
            raise ValueError('Local ZIP compression mismatch')
        payload = start + 30 + name_length + extra_length
        raw = reader.read(payload, payload + info.compress_size - 1)
        write_member(args.out, info.filename, decode_member(raw, info))

    with ThreadPoolExecutor(max_workers=8) as executor:
        list(executor.map(extract, items))
    print(f'Validated {len(items)} test members; transferred {reader.transferred} bytes')


if __name__ == '__main__':
    main()
