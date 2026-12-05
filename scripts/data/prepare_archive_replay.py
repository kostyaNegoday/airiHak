"""Add one hardlinked replay of original archive train to the existing mixed corpus.

The original case_ copy plus archive_repeat_ gives exactly 2x sample frequency.
Archive test is verified against existing validation, never appended to training.
"""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import shutil

CLASSES = ('apple', 'banana', 'pear', 'orange')


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def hardlink(source, target):
    target.parent.mkdir(parents=True, exist_ok=True)
    target.hardlink_to(source.resolve())


def histogram(root, split):
    paths = sorted((root/'labels'/split).glob('*.txt'))
    counts = Counter()
    negatives = 0
    for path in paths:
        rows = [line for line in path.read_text().splitlines() if line.strip()]
        negatives += not rows
        counts.update(int(line.split()[0]) for line in rows)
    return {'images':len(paths),'negative_images':negatives,
            'instances':{name:counts[i] for i,name in enumerate(CLASSES)}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--archive', type=Path, required=True,
                        help='Original extracted 240/60 Pascal VOC archive directory')
    parser.add_argument('--base', type=Path, default=Path('var/datasets/fruit-hard-negatives-c13'))
    parser.add_argument('--out', type=Path, default=Path('var/datasets/fruit-archive-replay-c14'))
    args = parser.parse_args()
    if args.out.exists():
        parser.error('--out must be a new directory')
    sources = {}
    image_counts = {}
    for split in ('train','val'):
        image_counts[split] = Counter(digest(p) for p in (args.base/'images'/split).iterdir() if p.is_file())
        sources[split] = set(image_counts[split])
    if sources['train'] & sources['val']:
        raise ValueError('Base dataset has exact image overlap across train/val')
    archive_train = sorted((args.archive/'train_zip/train').glob('*.jpg'))
    archive_test = sorted((args.archive/'test_zip/test').glob('*.jpg'))
    if len(archive_train) != 240 or len(archive_test) != 60:
        raise ValueError('Expected original 240 train / 60 test archive')
    train_records = []
    for path in archive_train:
        sha = digest(path)
        original = args.base/'images/train'/f'case_{path.name}'
        label = args.base/'labels/train'/f'case_{path.stem}.txt'
        if not original.is_file() or digest(original) != sha or not label.is_file():
            raise ValueError(f'Original archive train is not identically represented: {path}')
        if sha in sources['val']:
            raise ValueError(f'Archive train overlaps validation: {path}')
        # Require exactly one existing copy, so the one appended copy really is 2x.
        copies = image_counts['train'][sha]
        if copies != 1:
            raise ValueError(f'Expected one existing archive copy: {path}')
        xml = path.with_suffix('.xml')
        train_records.append({'source':str(path.resolve()),'source_image_sha256':sha,
                              'source_xml_sha256':digest(xml),'label_sha256':digest(label),
                              'existing':f'case_{path.name}','repeat':f'archive_repeat_{path.name}'})
    test_records = []
    for path in archive_test:
        sha = digest(path)
        if sha in sources['train'] or sha not in sources['val']:
            raise ValueError(f'Archive test not exclusively held out: {path}')
        test_records.append({'source':str(path.resolve()),'sha256':sha})
    args.out.mkdir(parents=True)
    validation = []
    for split in ('train','val'):
        for side in ('images','labels'):
            destination = args.out/side/split
            destination.mkdir(parents=True)
            for source in sorted((args.base/side/split).iterdir()):
                if not source.is_file() or source.suffix == '.cache':continue
                hardlink(source,destination/source.name)
                if split == 'val':
                    validation.append({'path':str((destination/source.name).relative_to(args.out)),
                                       'sha256':digest(source)})
    for record in train_records:
        name = Path(record['existing'])
        hardlink(args.base/'images/train'/name,args.out/'images/train'/record['repeat'])
        hardlink(args.base/'labels/train'/name.with_suffix('.txt'),
                 args.out/'labels/train'/Path(record['repeat']).with_suffix('.txt'))
    for source in args.base.glob('*.json'):
        shutil.copy2(source,args.out/source.name)
    (args.out/'data.yaml').write_text(
        f'path: {json.dumps(str(args.out.resolve()))}\ntrain: images/train\nval: images/val\n'
        'names: [apple, banana, pear, orange]\n')
    for entry in validation:
        if digest(args.out/entry['path']) != entry['sha256']:
            raise ValueError('Validation copy changed')
    manifest = {
        'recipe':'All base files retained; one additional hardlink per original archive TRAIN image/label, exactly 2x original archive training sample frequency. No archive test appended.',
        'base':str(args.base.resolve()),'archive':str(args.archive.resolve()),
        'labels':'Existing case_ YOLO labels reused byte-for-byte; source images checked against original archive; XML SHA retained.',
        'hardlink_warning':'Source/output images and labels share inodes; treat both as immutable.',
        'before':{s:histogram(args.base,s) for s in ('train','val')},
        'after':{s:histogram(args.out,s) for s in ('train','val')},
        'cross_split_exact_image_overlap':0,
        'archive_train_repeated':train_records,'archive_test_held_out':test_records,
        'validation_files':validation,
    }
    (args.out/'archive_replay_provenance.json').write_text(json.dumps(manifest,indent=2)+'\n')
    print(json.dumps({'output':str(args.out),'before':manifest['before'],'after':manifest['after']},indent=2))


if __name__ == '__main__':
    main()
