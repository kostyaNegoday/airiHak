#!/usr/bin/env python3
"""Append manually reviewed train-only pears and negatives, protecting held-out images.

uv run --locked python -m scripts.data.add_reviewed_pear_kiwi --base PATH --out PATH
The output must be new. No training or network access is performed.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import shutil
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps
from ultralytics.utils import YAML

ROOT = Path(__file__).resolve().parents[2]
SUFFIXES = {'.jpg', '.jpeg', '.png'}
PROTECTED = ('field_holdout', 'positive-field-test', 'negative-field-reviewed-v2',
             'negative-field-holdout')


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def signature(path):
    with Image.open(path) as image:
        image.load()
        size = image.size
        normalized = ImageOps.exif_transpose(image).convert('RGB')
        pixels = np.asarray(normalized.convert('L').resize((9, 8), Image.Resampling.BICUBIC))
        hashed = sum(int(pixels[y, x] > pixels[y, x + 1]) << (y * 8 + x)
                     for y in range(8) for x in range(8))
        return digest(path), hashed, size, image.getexif().get(274, 1)


def files(root):
    return sorted(path for path in root.rglob('*') if path.is_file() and path.suffix.lower() in SUFFIXES)


def validation_hashes(base):
    return {str(path.relative_to(base)): digest(path)
            for subtree in ('images/val', 'labels/val') for path in sorted((base / subtree).rglob('*'))
            if path.is_file()}


def build(args):
    base, source, out = args.base.resolve(), args.source.resolve(), args.out.resolve()
    if out.exists() or out == base or out == source or base in out.parents or source in out.parents:
        raise ValueError('Output must be new and outside base/source')
    if not (base / 'images/val').is_dir() or not (base / 'labels/val').is_dir():
        raise ValueError('Base must contain images/val and labels/val')
    manifest_bytes = args.manifest.read_bytes()
    manifest = json.loads(manifest_bytes)
    rows = manifest['images']
    if not isinstance(rows, list) or not rows:
        raise ValueError('Expected nonempty images list')
    config = YAML.load(base / 'data.yaml')
    names = config.get('names')
    if isinstance(names, dict):
        names = [names.get(i, names.get(str(i))) for i in range(len(names))]
    if names != ['apple', 'banana', 'pear', 'orange']:
        raise ValueError('Base classes must be apple, banana, pear, orange')
    if config.get('train') != 'images/train' or config.get('val') != 'images/val':
        raise ValueError('Base train/val paths must be images/train and images/val')
    allowed_sources = {'pear', 'kiwi', *args.negative_class}
    roots = [base / 'images/val'] + [ROOT / 'var/datasets' / name for name in PROTECTED] + args.protect
    protected = []
    for path in sorted(set(p.resolve() for root in roots for p in files(root))):
        sha, dhash, _, _ = signature(path)
        protected.append((sha, dhash, str(path)))
    seen_files = set()
    accepted, skipped = [], []
    for row in sorted(rows, key=lambda row: row['file']):
        relative = Path(row['file'])
        path = (source / relative).resolve()
        if (relative.is_absolute() or source not in path.parents or len(relative.parts) != 3
                or relative.parts[0] != 'train' or relative.parts[1] not in allowed_sources):
            raise ValueError(f'Expected an enabled train source class: {relative}')
        if str(relative) in seen_files or path.suffix.lower() not in SUFFIXES:
            raise ValueError(f'Duplicate path or unsupported format: {relative}')
        seen_files.add(str(relative))
        sha, dhash, (width, height), orientation = signature(path)
        if width <= 0 or height <= 0 or orientation != 1:
            raise ValueError(f'Invalid dimensions or non-normal EXIF orientation: {relative}')
        if 'sha256' in row and row['sha256'] != sha:
            raise ValueError(f'Source hash mismatch: {relative}')
        if any(key in row and row[key] != value for key, value in (('width', width), ('height', height))):
            raise ValueError(f'Source dimensions mismatch: {relative}')
        boxes, labels = row['boxes'], []
        if not isinstance(boxes, list) or bool(boxes) != (relative.parts[1] == 'pear'):
            raise ValueError(f'Pear requires boxes; reviewed negatives require empty boxes: {relative}')
        for box in boxes:
            coords = box['bbox_xyxy']
            if box['class_name'] != 'pear' or not isinstance(coords, list) or len(coords) != 4 or any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) for v in coords):
                raise ValueError(f'Invalid pear annotation: {relative}')
            x1, y1, x2, y2 = coords
            if not (0 <= x1 < x2 <= 1 and 0 <= y1 < y2 <= 1):
                raise ValueError(f'Invalid normalized geometry: {relative}')
            labels.append(f'2 {(x1+x2)/2:.10f} {(y1+y2)/2:.10f} {x2-x1:.10f} {y2-y1:.10f}')
        conflict = next(((other, 'exact' if sha == other_sha else 'dhash<=4')
                         for other_sha, other_hash, other in protected
                         if sha == other_sha or (dhash ^ other_hash).bit_count() <= 4), None)
        record = dict(row, sha256=sha, dhash64=f'{dhash:016x}', width=width, height=height)
        if conflict:
            skipped.append(dict(record, reason=conflict[1], conflicts_with=conflict[0]))
            continue
        name = f'imagescv_v8_{relative.parts[1]}_{path.stem}_{sha[:12]}'
        accepted.append((path, name, labels, record))
        protected.append((sha, dhash, str(path)))
    if not accepted:
        raise ValueError('No new images passed protection checks')
    before = validation_hashes(base)
    out.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=f'.{out.name}-', dir=out.parent))
    try:
        shutil.copytree(base, staging, dirs_exist_ok=True)
        for path, name, labels, record in accepted:
            target = staging / 'images/train' / (name + path.suffix.lower())
            label_path = staging / 'labels/train' / (name + '.txt')
            if target.exists() or label_path.exists():
                raise ValueError(f'Output filename collision: {name}')
            target.parent.mkdir(parents=True, exist_ok=True)
            label_path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, target)
            label_path.write_text('\n'.join(labels) + ('\n' if labels else ''))
            record['output_image'] = str(target.relative_to(staging))
            record['output_label'] = str(label_path.relative_to(staging))
        if before != validation_hashes(staging):
            raise ValueError('Validation changed during copy')
        config['path'] = str(out)
        YAML.save(staging / 'data.yaml', config)
        manifest_label = args.manifest.stem
        (staging / f'{manifest_label}_source.json').write_bytes(manifest_bytes)
        report = dict(source_root=str(source), base=str(base), manifest_sha256=hashlib.sha256(manifest_bytes).hexdigest(),
                      source_metadata={k: v for k, v in manifest.items() if k != 'images'},
                      protected_roots=[str(root) for root in roots], validation_sha256=before,
                      added=[record for _, _, _, record in accepted], skipped=skipped)
        (staging / f'{manifest_label}_build.json').write_text(json.dumps(report, indent=2) + '\n')
        staging.rename(out)
    except BaseException:
        shutil.rmtree(staging)
        raise
    print(json.dumps(dict(output=str(out), added=len(accepted), skipped=len(skipped))))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--source', type=Path, default=ROOT / 'var/datasets/imagescv-pear/original-v8')
    parser.add_argument('--manifest', type=Path, default=ROOT / 'scripts/data/reviewed_pear_kiwi_v8.json')
    parser.add_argument('--protect', type=Path, action='append', default=[], help='Additional protected image root')
    parser.add_argument('--negative-class', choices=('apple', 'banana', 'lemon', 'orange'), action='append',
                        default=[], help='Enable a reviewed train source class that has no whole core fruit')
    build(parser.parse_args())


if __name__ == '__main__':
    main()
