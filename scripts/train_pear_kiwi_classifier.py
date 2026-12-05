"""Experimental whole-image pear/kiwi ridge classifier; CPU frozen features only."""
import argparse
from collections import Counter
import hashlib
import io
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps

SOURCE = 'https://www.kaggle.com/api/v1/datasets/download/kritikseth/fruit-and-vegetable-image-recognition?datasetVersionNumber=8'
CLASSES = ('kiwi', 'pear')


def dhash(image):
    array = np.asarray(image.convert('L').resize((9, 8), Image.Resampling.BILINEAR))
    return sum(int(array[y, x] > array[y, x+1]) << (8*y+x) for y in range(8) for x in range(8))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data', type=Path, default=Path('var/datasets/imagescv-pear/original-v8'))
    parser.add_argument('--out', type=Path, default=Path('var/artifacts/pear-kiwi-v1'))
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    records = []
    for path in sorted(args.data.rglob('*')):
        if path.is_file() and path.suffix.lower() in ('.jpg', '.jpeg', '.png', '.webp'):
            split, label, name = path.relative_to(args.data).parts
            if split not in ('train', 'test', 'validation') or label not in CLASSES:
                raise ValueError(f'Unexpected source path {path}')
            with Image.open(path) as image:
                image = ImageOps.exif_transpose(image).convert('RGB')
                perceptual = dhash(image)
            records.append({'path': str(path), 'relative': f'{split}/{label}/{name}', 'split': split, 'label': label, 'sha256': hashlib.sha256(path.read_bytes()).hexdigest(), 'dhash': perceptual})
    parent = list(range(len(records)))
    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    for i, row in enumerate(records):
        for j in range(i):
            other = records[j]
            if row['sha256'] == other['sha256'] or (row['dhash'] ^ other['dhash']).bit_count() <= 2:
                parent[root(i)] = root(j)
    groups = {}
    for i, row in enumerate(records): groups.setdefault(root(i), []).append(i)
    selected = {'train': [], 'test': [], 'validation': []}
    exclusions = []
    for members in groups.values():
        labels = {records[i]['label'] for i in members}
        group_name = min(records[i]['sha256'] for i in members)
        for i in members: records[i]['group'] = group_name
        if len(labels) != 1:
            exclusions.extend({'file': records[i]['relative'], 'reason': 'conflicting duplicate group labels'} for i in members)
            continue
        # Entire near-duplicate group belongs to the most protected official split.
        split = next(s for s in ('test', 'validation', 'train') if any(records[i]['split'] == s for i in members))
        representative = min((i for i in members if records[i]['split'] == split), key=lambda i: records[i]['relative'])
        selected[split].append(representative)
        exclusions.extend({'file': records[i]['relative'], 'reason': f'duplicate group retained in {split}'} for i in members if i != representative)
    for split in ('train', 'test'):
        ids = selected[split]
        if set(records[i]['label'] for i in ids) != set(CLASSES):
            raise ValueError(f'Both classes required in {split}')
    manifest = {'source': SOURCE, 'source_version': 8, 'classes': CLASSES, 'folder_counts': dict(Counter(f"{r['split']}/{r['label']}" for r in records)), 'split_files': {s: [records[i]['relative'] for i in ids] for s, ids in selected.items()}, 'records': records, 'excluded': exclusions, 'group_rule': 'Transitive exact SHA256 or grayscale dHash Hamming <=2; protect official test then validation; one representative per group; exclude conflicting-label groups'}
    (args.out/'split-manifest.json').write_text(json.dumps(manifest, indent=2)+'\n')
    print(json.dumps({'split_counts': {s:dict(Counter(records[i]['label'] for i in ids)) for s,ids in selected.items()}, 'manifest': str(args.out/'split-manifest.json')}), flush=True)
    import torch
    import torch.nn.functional as F
    from torchvision import transforms as T
    from torchvision.models import mobilenet_v3_small, MobileNet_V3_Small_Weights
    torch.set_num_threads(2)
    torch.manual_seed(1234)
    weights = MobileNet_V3_Small_Weights.IMAGENET1K_V1
    prep = T.Compose([T.Resize(232), T.CenterCrop(224), T.ToTensor(), T.Normalize(mean=weights.transforms().mean, std=weights.transforms().std)])
    model = mobilenet_v3_small(weights=weights).cpu().eval()
    def embed(images):
        features = []
        with torch.inference_mode():
            for start in range(0, len(images), 16):
                batch = torch.stack([prep(image) for image in images[start:start+16]])
                features.append(F.adaptive_avg_pool2d(model.features(batch), 1).flatten(1).numpy())
        return np.concatenate(features).astype(np.float64)
    all_ids = selected['train'] + selected['validation'] + selected['test']
    images = []
    for i in all_ids:
        with Image.open(records[i]['path']) as image: images.append(ImageOps.exif_transpose(image).convert('RGB').copy())
    features = embed(images)
    index = {i:j for j,i in enumerate(all_ids)}
    train = features[:len(selected['train'])]
    mean, scale = train.mean(0), np.maximum(train.std(0), 1e-6)
    def normalized(x):
        x = (x-mean)/scale
        return x/np.maximum(np.linalg.norm(x, axis=1, keepdims=True), 1e-12)
    x = normalized(train)
    y = np.asarray([CLASSES.index(records[i]['label']) for i in selected['train']])
    targets = np.eye(2)[y]*2-1
    # Fixed alpha=1 dual ridge; no validation/test-driven hyperparameter selection.
    coef = x.T @ np.linalg.solve(x@x.T + np.eye(len(x)), targets)
    np.savez_compressed(args.out/'ridge-head.npz', mean=mean, scale=scale, weights=coef, classes=np.asarray(CLASSES))
    metrics = {}
    predictions = []
    for split in ('validation','test'):
        ids = selected[split]
        if not ids:
            metrics[split] = {'n':0,'note':'No independent representatives after duplicate-group protection of test'}
            continue
        pred = (normalized(features[[index[i] for i in ids]])@coef).argmax(1)
        truth = np.asarray([CLASSES.index(records[i]['label']) for i in ids])
        cm = np.zeros((2,2),int)
        for i,a,b in zip(ids,truth,pred):
            cm[a,b] += 1
            predictions.append({'file':records[i]['relative'],'split':split,'truth':CLASSES[a],'prediction':CLASSES[b]})
        per_class = {}
        for k,name in enumerate(CLASSES):
            tp = int(cm[k,k]);fp=int(cm[:,k].sum()-tp);fn=int(cm[k,:].sum()-tp)
            per_class[name] = {'support':int(cm[k,:].sum()),'precision':tp/max(tp+fp,1),'recall':tp/max(tp+fn,1),'f1':2*tp/max(2*tp+fp+fn,1)}
        metrics[split] = {'n':len(ids),'accuracy':float(np.trace(cm)/cm.sum()),'per_class':per_class,'confusion_true_rows_pred_columns':cm.tolist()}
    # True pear crops are outside this source; report separately, never used for fitting.
    external = []
    for name in ('pear-red-nobbip.jpg','pear-x2-unuplusunu.jpg'):
        base = Path('var/datasets/positive-field-test')
        path = base/'images'/name
        label_path = base/'labels'/f'{Path(name).stem}.txt'
        if not path.is_file() or not label_path.is_file(): continue
        with Image.open(path) as image:
            image = image.convert('RGB')
            for ordinal,line in enumerate(label_path.read_text().splitlines()):
                category,cx,cy,w,h = map(float,line.split())
                if category != 2: continue
                crop = image.crop(((cx-w/2)*image.width,(cy-h/2)*image.height,(cx+w/2)*image.width,(cy+h/2)*image.height))
                pred=int((normalized(embed([crop]))@coef).argmax(1)[0])
                external.append({'file':str(path),'ordinal':ordinal,'truth':'pear','prediction':CLASSES[pred]})
    report = {'command': 'python -m scripts.train_pear_kiwi_classifier', 'torch_version': torch.__version__, 'training_counts': dict(Counter(records[i]['label'] for i in selected['train'])), 'excluded_duplicate_records':len(exclusions), 'source':SOURCE,'source_version':8,'folder_counts':manifest['folder_counts'],'group_rule':manifest['group_rule'],'split_manifest':str(args.out/'split-manifest.json'),'model':'ImageNet MobileNetV3-small frozen 224px CPU features; train standardized and L2-normalized; alpha=1 dual ridge; two CPU threads; no hyperparameter search','metrics':metrics,'external_pear_crops':external,'predictions':predictions,'limitations':['Not the exact 78-image images.cv curated ZIP; this is pinned Kaggle kritikseth source version8.','Whole-image binary classification cannot localize fruit.','Arbitrary inputs, generic negatives, other fruit and mixed scenes cannot be accepted by forced binary inference.','Source labels are not manually audited; dHash grouping does not establish independence of different views or transformations.','Small test; perfect performance on 17 examples does not establish robust generalization. External pear crops have no matched external kiwi control; cross-source transformed overlap is not audited.','User images-4 is a mixed scene, excluded from fitting and from whole-image binary metrics.']}
    output = Path('ml/reports/pear-kiwi-classifier-v1.json')
    output.write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps({'report':str(output),'metrics':metrics,'external':external},indent=2),flush=True)


if __name__ == '__main__':
    main()
