"""Audit a case-photo YOLO corpus; eligibility and any public-photo exception need review."""
import argparse
import csv
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path

from PIL import Image, ImageOps

from ml.detector import CLASSES
from scripts.evaluate_detector import ground_truth


def audit(root: Path, manifest: Path) -> dict:
    errors = []
    declared = {}
    with manifest.open(newline='', encoding='utf-8-sig') as stream:
        reader = csv.DictReader(stream)
        if not {'image', 'capture_group'} <= set(reader.fieldnames or []):
            raise ValueError('CSV requires image,capture_group columns')
        for row in reader:
            image = (row['image'] or '').strip()
            group = (row['capture_group'] or '').strip()
            if image in declared:
                errors.append(f'Duplicate manifest row: {image}')
            if not group:
                errors.append(f'Missing capture_group: {image}')
            declared[image] = group
    hashes = defaultdict(list)
    groups = defaultdict(set)
    seen = set()
    summaries = {}
    for split in ('train', 'val'):
        counts = Counter()
        negatives = positives = 0
        directory = root / 'images' / split
        if not directory.is_dir():
            errors.append(f'Missing image directory: images/{split}')
        paths = sorted(p for p in directory.iterdir() if p.is_file() and p.suffix.lower() in {'.jpg', '.jpeg', '.png'}) if directory.is_dir() else []
        stems = Counter(p.stem for p in paths)
        for stem, count in stems.items():
            if count > 1:
                errors.append(f'Ambiguous label stem: {split}/{stem}')
        for path in paths:
            relative = path.relative_to(root).as_posix()
            seen.add(relative)
            group = declared.get(relative)
            if not group:
                errors.append(f'Image lacks declared capture group: {relative}')
            else:
                groups[group].add(split)
            hashes[hashlib.sha256(path.read_bytes()).hexdigest()].append(relative)
            label = root / 'labels' / split / (path.stem + '.txt')
            try:
                with Image.open(path) as image:
                    image.load()
                    targets = ground_truth(label, ImageOps.exif_transpose(image).size)
                counts.update(category for category, _ in targets)
                positives += bool(targets)
                negatives += not targets
            except (OSError, ValueError) as exc:
                errors.append(f'Invalid image/annotation {relative}: {exc}')
        summaries[split] = {'images': len(paths), 'positive_images': positives, 'negative_images': negatives,
                            'instances': {name: counts[i] for i, name in enumerate(CLASSES)}}
    for image in sorted(set(declared) - seen):
        errors.append(f'Manifest image absent from train/val: {image}')
    duplicates = [paths for paths in hashes.values() if len(paths) > 1]
    if duplicates:
        errors.append(f'Exact duplicate groups (also within splits): {len(duplicates)}')
    crossing = sorted(group for group, splits in groups.items() if len(splits) > 1)
    if crossing:
        errors.append(f'Capture groups cross train/val: {len(crossing)}')
    total = {key: sum(s[key] for s in summaries.values()) for key in ('images', 'positive_images', 'negative_images')}
    total['instances'] = {name: sum(s['instances'][name] for s in summaries.values()) for name in CLASSES}
    summaries['total'] = total
    minima = {'train': {'images': 150, 'negative_images': 30},
              'val': {'images': 50, 'negative_images': 10},
              'total': {'images': 200, 'positive_images': 160, 'negative_images': 40}}
    for split, required in minima.items():
        for field, minimum in required.items():
            actual = summaries[split][field]
            if actual < minimum:
                errors.append(f'{split}.{field}: {actual} < {minimum} (missing {minimum-actual})')
        for name, actual in summaries[split]['instances'].items():
            minimum = {'train': 40, 'val': 15, 'total': 60}[split]
            if actual < minimum:
                errors.append(f'{split}.instances.{name}: {actual} < {minimum} (missing {minimum-actual})')
    return {'passed': not errors, 'counts': summaries, 'errors': errors,
            'exact_duplicate_groups': duplicates, 'cross_split_capture_groups': crossing,
            'limitations': 'Declared case photographs only. Eligibility, any public-photo exception, capture dates, near duplicates, '
                           'correct labels and undeclared capture relationships require human review. '
                           'This audit does not certify training or organizer evaluation.'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dataset', required=True, type=Path)
    parser.add_argument('--manifest', required=True, type=Path)
    parser.add_argument('--out', type=Path)
    args = parser.parse_args()
    try:
        report = audit(args.dataset, args.manifest)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    rendered = json.dumps(report, ensure_ascii=False, indent=2) + '\n'
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(rendered)
    print(rendered, end='')
    raise SystemExit(0 if report['passed'] else 1)


if __name__ == '__main__':
    main()
