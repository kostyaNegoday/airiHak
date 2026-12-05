"""CPU-only fixed Sapek ridge-head transfer to Mendeley v2 declared test boxes.

Requires range-extracted BANANA_DATASET images/test and labels/test; never trains.
Filename stage and annotation class must agree consistently; four model outputs retained.
"""
import hashlib
import io
import json
from pathlib import Path

import numpy as np
from PIL import Image
from scripts.appearance_banana_sapek_eval import dhash, hsv_features

FILENAME_STAGES = {'unripe': 'green', 'ripe': 'ripe', 'overripe': 'overripe'}
YOLO_STAGES = {0: 'green', 1: 'ripe', 2: 'overripe'}


def main():
    import torch
    import torch.nn.functional as F
    import pyarrow.parquet as pq
    from torchvision import transforms as T
    from torchvision.models import mobilenet_v3_small, MobileNet_V3_Small_Weights

    torch.set_num_threads(2)
    root = Path('var/datasets/mendeley-banana-v2')
    data = root / 'BANANA_DATASET'
    head_path = Path('var/datasets/banana-maturity/sapek-linear-ridge-head.npz')
    head = np.load(head_path)
    classes = head['classes'].tolist()
    if classes != ['green', 'half-ripe', 'ripe', 'overripe']:
        raise ValueError('Unexpected saved head class order')
    if (head['mean'].shape != (615,) or head['scale'].shape != (615,)
            or head['weights'].shape != (615, 4) or np.any(head['scale'] <= 0)):
        raise ValueError('Unexpected saved head dimensions or scaling')
    source = pq.read_table('var/datasets/banana-maturity/bananaid.parquet').to_pylist()
    source_bytes = [r['image']['bytes'] for r in source]
    source_dh = [dhash(b) for b in source_bytes]
    source_sha = {hashlib.sha256(b).hexdigest() for b in source_bytes}
    records, excluded, seen = [], [], []
    invalid_boxes, conflicting_labels = [], []
    paths = sorted((data / 'images/test').glob('*.jpg'))
    if not paths:
        raise ValueError('No Mendeley test images found')
    for path in paths:
        b = path.read_bytes()
        sha, dh = hashlib.sha256(b).hexdigest(), dhash(b)
        rows = (data / 'labels/test' / (path.stem + '.txt')).read_text().splitlines()
        stage = path.stem.split('_')[0]
        if stage not in FILENAME_STAGES:
            raise ValueError(f'Unrecognized filename stage: {path.name}')
        label = FILENAME_STAGES[stage]
        boxes = []
        with Image.open(io.BytesIO(b)) as image:
            image = image.convert('RGB')
            for row in rows:
                c, x, y, w, h = map(float, row.split())
                if (not c.is_integer() or c not in YOLO_STAGES
                        or not np.isfinite([c, x, y, w, h]).all() or w <= 0 or h <= 0):
                    raise ValueError(f'Invalid YOLO annotation: {path.name}: {row}')
                if YOLO_STAGES[int(c)] != label:
                    conflicting_labels.append({
                        'file': path.name, 'filename_stage': label, 'annotation_stage': YOLO_STAGES[int(c)]
                    })
                    continue
                bounds = np.array([x-w/2, y-h/2, x+w/2, y+h/2])
                if bounds.min() < -1e-5 or bounds.max() > 1+1e-5:
                    invalid_boxes.append({'file': path.name, 'label': row})
                    continue
                box = bounds * [image.width, image.height, image.width, image.height]
                crop = image.crop(tuple(box))
                out = io.BytesIO()
                crop.save(out, format='PNG')
                boxes.append(out.getvalue())
        near = min((dh ^ d).bit_count() for d in source_dh)
        duplicate = any((dh ^ d).bit_count() <= 1 for d in seen)
        seen.append(dh)
        if sha in source_sha or near <= 1 or duplicate:
            excluded.append({'file': path.name, 'source_min_dhash': near, 'within_test_duplicate': duplicate})
            continue
        records.extend({'file': path.name, 'bytes': crop, 'label': label} for crop in boxes)
    if not records:
        raise ValueError('No valid nonduplicate crops remain')
    weights = MobileNet_V3_Small_Weights.IMAGENET1K_V1
    # Same transform order, sizes and normalization as appearance_banana_sapek_eval.
    prep = T.Compose([
        T.Resize(104), T.CenterCrop(96), T.ToTensor(),
        T.Normalize(mean=weights.transforms().mean, std=weights.transforms().std),
    ])
    model = mobilenet_v3_small(weights=weights).cpu().eval()
    predictions = []
    with torch.inference_mode():
        for start in range(0, len(records), 32):
            batch = records[start:start+32]
            xx = torch.stack([prep(Image.open(io.BytesIO(r['bytes'])).convert('RGB')) for r in batch])
            emb = F.adaptive_avg_pool2d(model.features(xx), 1).flatten(1).numpy()
            features = np.concatenate([emb, np.asarray([hsv_features(r['bytes']) for r in batch])], axis=1)
            features = (features-head['mean'])/head['scale']
            features /= np.maximum(np.linalg.norm(features, axis=1, keepdims=True), 1e-12)
            predictions.extend((features @ head['weights']).argmax(1).tolist())
    cm = np.zeros((4,4), int)
    for record, prediction in zip(records, predictions):
        cm[classes.index(record['label']), prediction] += 1
    recalls = {c: float(cm[i,i]/cm[i].sum()) if cm[i].sum() else None for i,c in enumerate(classes)}
    report = {
        'source': 'https://data.mendeley.com/datasets/56c75hvm7r/2',
        'head_sha256': hashlib.sha256(head_path.read_bytes()).hexdigest(),
        'method': 'Existing fixed four-output BananaID-trained Sapek ridge head; CPU 96px MobileNet+HSV, declared test bbox crops; no fitting or threshold selection',
        'classes': classes,
        'class_mapping': YOLO_STAGES,
        'conflicting_labels_excluded': conflicting_labels,
        'n_crops': len(records),
        'n_images': len(set(r['file'] for r in records)),
        'accuracy': float(np.trace(cm)/cm.sum()),
        'macro_recall': float(np.mean([r for r in recalls.values() if r is not None])),
        'per_class_recall': recalls,
        'confusion_true_rows_pred_columns': cm.tolist(),
        'excluded_images': excluded,
        'invalid_boxes_excluded': invalid_boxes,
        'limitations': [
            'Only declared test images downloaded; source train/val near-duplicate audit unavailable under 250 MB budget.',
            'All BananaID source images screened by exact SHA and whole-image dHash <=1; test images deduplicated with whole-image dHash <=1.',
            'Crop-level transformed overlap remains possible; dataset-provided labels not manually reviewed.',
            'Half-ripe predictions retained and counted incorrect for three-stage test.',
        ],
        'predictions': [
            {'file': record['file'], 'truth': record['label'], 'prediction': classes[prediction]}
            for record, prediction in zip(records, predictions)
        ],
    }
    out = Path('ml/reports/banana-maturity-mendeley-v2.json')
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps({k:report[k] for k in ['n_crops','n_images','accuracy','macro_recall','per_class_recall']}))


if __name__ == '__main__':
    main()
