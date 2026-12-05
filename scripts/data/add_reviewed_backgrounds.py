"""Add four manually reviewed COCO128 train-pool photos as train-only negatives."""
import argparse
import hashlib
import json
import shutil
import zipfile
from pathlib import Path

from ultralytics.utils import YAML

from scripts.prepare_fruits360 import background_files

# Visually reviewed at original aspect ratio, 2026-12-05: no whole target fruit.
REVIEWED = {283: 'Wine bottle and glass on a table',
            486: 'Commercial kitchen with empty preparation counter',
            605: 'Coffee and pastries on a cafe table',
            620: 'Pizza oven and kitchen equipment'}


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--archive', type=Path, default=Path('var/datasets/coco128.zip'))
    parser.add_argument('--base', type=Path, default=Path('var/datasets/fruit-domain-v8'))
    parser.add_argument('--out', type=Path, default=Path('var/datasets/fruit-domain-v9'))
    parser.add_argument('--coco', type=Path, default=Path('var/datasets/coco2017'))
    args = parser.parse_args()
    if args.out.exists():
        parser.error('Output must not already exist')
    pool = {name for name, _ in background_files(args.archive)['train']}
    # Every local COCO holdout version is excluded by original source ID.
    excluded = set()
    holdouts = sorted(args.coco.glob('holdout*/coco-source.json'))
    if not holdouts:
        parser.error('COCO holdout manifests required for source-ID exclusion')
    for path in holdouts:
        for row in json.loads(path.read_text())['images']:
            excluded.add(int(Path(row['key']).name))
    protected = [p for p in (args.base/'images'/'val').iterdir() if p.is_file()]
    for directory in args.coco.glob('holdout*'):
        protected.extend(p for p in directory.rglob('*.jpg'))
    forbidden_hashes = {digest(p) for p in protected}
    existing_hashes = {digest(p) for p in (args.base/'images'/'train').glob('*.jpg')}
    rows, payloads = [], []
    with zipfile.ZipFile(args.archive) as archive:
        for image_id, review in REVIEWED.items():
            name = f'coco128/images/train2017/{image_id:012d}.jpg'
            if name not in pool or image_id in excluded:
                parser.error(f'Protected/non-training source ID: {image_id}')
            payload = archive.read(name)
            sha = hashlib.sha256(payload).hexdigest()
            if sha in forbidden_hashes or sha in existing_hashes:
                parser.error(f'Duplicate protected/existing image: {name}')
            target = f'coco128_negative_{image_id:012d}.jpg'
            rows.append({'image_id': image_id, 'archive_path': name, 'sha256': sha,
                         'group': f'coco:train2017:{image_id:012d}', 'split': 'train',
                         'output_image': f'images/train/{target}', 'review': review,
                         'source_url': f'https://cocodataset.org/#explore?id={image_id}',
                         'image_url': f'https://images.cocodataset.org/train2017/{image_id:012d}.jpg'})
            payloads.append((target, payload))
    shutil.copytree(args.base, args.out, ignore=shutil.ignore_patterns('*.cache'))
    for name, payload in payloads:
        (args.out/'images'/'train'/name).write_bytes(payload)
        (args.out/'labels'/'train'/Path(name).with_suffix('.txt')).write_text('')
    config = YAML.load(args.base / 'data.yaml')
    config['path'] = str(args.out.resolve())
    YAML.save(args.out / 'data.yaml', config)
    manifest = {'archive': str(args.archive), 'archive_sha256': digest(args.archive),
                'archive_source': 'https://github.com/ultralytics/assets/releases/download/v0.0.0/coco128.zip',
                'url_provenance': 'Source IDs and train2017 subset come from archive member paths; '
                                  'COCO explore/image URLs are reconstructed, not embedded archive metadata.',
                'base': str(args.base), 'reviewed_on': '2026-12-05',
                'holdout_manifests_checked': [str(p) for p in holdouts],
                'review_scope': 'Four original photographs inspected visually; no whole apple, banana, pear or orange. '
                                'Existing val copied byte for byte. These are public photos, not own capture.',
                'images': rows}
    (args.out/'reviewed_background_sources.json').write_text(json.dumps(manifest, indent=2)+'\n')
    for side in ('images', 'labels'):
        source = args.base/side/'val'
        target = args.out/side/'val'
        source_hashes = {p.name: digest(p) for p in source.iterdir() if p.is_file()}
        target_hashes = {p.name: digest(p) for p in target.iterdir() if p.is_file()}
        if source_hashes != target_hashes:
            raise RuntimeError(f'Validation changed during copy: {side}')
    print(json.dumps({'added_train_negatives': len(rows), 'out': str(args.out), 'validation_unchanged': True}))


if __name__ == '__main__':
    main()
