"""Record exact YOLO directory inputs and software versions before training."""

import hashlib
import importlib.metadata
import platform
from collections import Counter
from pathlib import Path

from PIL import Image, ImageOps
from ultralytics.data.utils import IMG_FORMATS, img2label_paths
from ultralytics.utils import DATASETS_DIR, YAML

from ml.detector import CLASSES
from scripts.evaluate_detector import evaluation_fingerprint, ground_truth


def training_manifest(data: Path, weights: Path):
    config = YAML.load(data)
    names = config.get('names')
    if isinstance(names, dict):
        names = [names.get(index, names.get(str(index))) for index in range(len(names))]
    if names != list(CLASSES):
        raise ValueError('Provenance requires apple/banana/pear/orange class order')
    root = Path(config['path']) if config.get('path') else data.resolve().parent
    if not root.exists() and not root.is_absolute():
        root = (DATASETS_DIR / root).resolve()
    root = root.resolve()
    splits = {}
    for split in ('train', 'val'):
        value = config.get(split)
        if not isinstance(value, str):
            raise ValueError(f'Provenance requires one directory for {split}')
        images = root / value
        if not images.is_dir():
            raise ValueError(f'Training provenance requires a directory split: {images}')
        if any(p.is_dir() for p in images.iterdir()):
            raise ValueError(f'Provenance requires a flat image directory: {images}')
        paths = sorted(p for p in images.iterdir() if p.is_file() and p.suffix[1:].lower() in IMG_FORMATS)
        if not paths:
            raise ValueError(f'Empty {split} split')
        if 'images' not in images.parts:
            raise ValueError(f'Cannot map image directory to labels: {images}')
        labels = Path(img2label_paths([str(paths[0])])[0]).parent
        if len({p.stem for p in paths}) != len(paths):
            raise ValueError(f'Duplicate image stems in {split}')
        counts = Counter()
        negatives = 0
        hashes = set()
        for path in paths:
            with Image.open(path) as image:
                size = ImageOps.exif_transpose(image).size
            targets = ground_truth(labels / (path.stem + '.txt'), size)
            counts.update(category for category, _ in targets)
            negatives += not targets
            with path.open('rb') as stream:
                hashes.add(hashlib.file_digest(stream, 'sha256').hexdigest())
        splits[split] = {
            'images': len(paths), 'negative_images': negatives,
            'instances': {name: counts[index] for index, name in enumerate(CLASSES)},
            'dataset_sha256': evaluation_fingerprint(paths, labels),
            'image_sha256': sorted(hashes),
        }
    overlap = set(splits['train']['image_sha256']) & set(splits['val']['image_sha256'])
    if overlap:
        raise ValueError(f'{len(overlap)} identical images cross train/val splits')
    with weights.open('rb') as stream:
        digest = hashlib.file_digest(stream, 'sha256').hexdigest()
    return {
        'initial_weights_sha256': digest, 'data_yaml': config, 'splits': splits,
        'python': platform.python_version(), 'platform': platform.platform(),
        'packages': {name: importlib.metadata.version(name) for name in ('torch', 'ultralytics', 'pillow')},
        'limits': 'Exact-content audit does not establish independence of adjacent frames or transformed copies.',
    }
