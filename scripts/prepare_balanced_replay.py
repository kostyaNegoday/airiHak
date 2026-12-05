"""Build a deterministic domain-v9 replay with fewer orchard source frames."""

import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import shutil

CLASSES = ('apple', 'banana', 'pear', 'orange')


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def labels(path):
    counts = Counter()
    for line in path.read_text().splitlines():
        if line.strip():
            category, *_ = line.split()
            category = int(category)
            if category not in range(4):
                raise ValueError(f'Invalid class: {path}')
            counts[category] += 1
    return counts


def summarize(root, split):
    counts = Counter()
    negatives = 0
    paths = sorted((root / 'labels' / split).glob('*.txt'))
    for path in paths:
        row = labels(path)
        counts.update(row)
        negatives += not row
    return {
        'images': len(paths), 'negative_images': negatives,
        'instances': {name: counts[i] for i, name in enumerate(CLASSES)},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base', type=Path, default=Path('var/datasets/fruit-domain-v9'))
    parser.add_argument('--out', type=Path, default=Path('var/datasets/fruit-balanced-v10'))
    parser.add_argument('--seed', type=int, default=1234)
    parser.add_argument('--orchard-sources', type=int, default=12)
    args = parser.parse_args()
    if args.out.exists():
        parser.error('--out must be a new directory')
    groups = defaultdict(list)
    for path in sorted((args.base / 'labels/train').glob('pear640_*.txt')):
        group = path.stem.removeprefix('pear640_').rsplit('_', 1)[0]
        counts = labels(path)
        if set(counts) != {2}:
            raise ValueError(f'Expected nonempty pear-only tile: {path}')
        groups[group].append((path, counts[2]))
    # Prefer <=15-box tiles, then hash-rank sources; never take two tiles from a frame.
    def rank(name):
        return hashlib.sha256(f'{args.seed}:{name}'.encode()).hexdigest()

    candidates = []
    for group, rows in groups.items():
        tile, count = min(rows, key=lambda row: (row[1] > 15, rank(row[0].name)))
        candidates.append((group, tile, count))
    candidates.sort(key=lambda row: (row[2] > 15, rank(row[0])))
    if not 1 <= args.orchard_sources <= len(candidates):
        raise ValueError(f'--orchard-sources must be between 1 and {len(candidates)}')
    selected = candidates[:args.orchard_sources]
    keep_orchard = {path.stem for _, path, _ in selected}
    args.out.mkdir(parents=True)
    inventory = []
    for split in ('train', 'val'):
        for side in ('images', 'labels'):
            destination = args.out / side / split
            destination.mkdir(parents=True)
            for source in sorted((args.base / side / split).iterdir()):
                if not source.is_file() or source.suffix == '.cache':
                    continue
                if (split == 'train' and source.name.startswith('pear640_')
                        and source.stem not in keep_orchard):
                    continue
                target = destination / source.name
                shutil.copy2(source, target)
                sha = digest(source)
                if digest(target) != sha:
                    raise ValueError(f'Copy mismatch: {source}')
                inventory.append({'path': str(target.relative_to(args.out)), 'sha256': sha})
    for source in sorted(args.base.glob('*.json')):
        shutil.copy2(source, args.out / source.name)
    (args.out / 'data.yaml').write_text(
        f'path: {json.dumps(str(args.out.resolve()))}\n'
        'train: images/train\nval: images/val\nnames: [apple, banana, pear, orange]\n'
    )
    # Verify no validation files were removed or added, in addition to per-file SHA checks.
    for side in ('images', 'labels'):
        original = {p.name for p in (args.base / side / 'val').iterdir() if p.is_file() and p.suffix != '.cache'}
        copied = {p.name for p in (args.out / side / 'val').iterdir()}
        if original != copied:
            raise ValueError('Validation inventory changed')
    recipe = {
        'base': str(args.base.resolve()), 'seed': args.seed,
        'selection': f'{args.orchard_sources} distinct orchard source IDs; one tile per source; '
                     'prefer <=15 boxes; SHA256(seed:name) ordering',
        'unchanged': 'All non-orchard training files, all validation files, and source metadata copied byte-for-byte; copied source manifests describe original source collections, not replay sampling.',
        'orchard_source_groups': [
            {'group': group, 'tile': path.stem, 'pear_instances': count}
            for group, path, count in selected
        ],
        'orchard_sources_available': len(groups),
        'orchard_tiles_removed': sum(map(len, groups.values())) - len(selected),
        'before': {s: summarize(args.base, s) for s in ('train', 'val')},
        'after': {s: summarize(args.out, s) for s in ('train', 'val')},
        'files': inventory,
    }
    (args.out / 'replay_recipe.json').write_text(json.dumps(recipe, indent=2) + '\n')
    print(json.dumps({k: recipe[k] for k in ('before', 'after', 'orchard_tiles_removed', 'orchard_source_groups')}, indent=2))


if __name__ == '__main__':
    main()
