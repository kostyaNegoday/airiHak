"""Offline raw-margin kiwi veto on emitted adaptive-YOLO pear candidates only."""
from collections import defaultdict
import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps


def main():
    import torch
    import torch.nn.functional as F
    from torchvision import transforms as T
    from torchvision.models import mobilenet_v3_small, MobileNet_V3_Small_Weights
    from ml.detector import Detector
    from scripts.evaluate_detector import iou

    torch.set_num_threads(2)
    detector_weights = Path('var/artifacts/models/fruit-detector.pt')
    detector_config = Path('ml/fruit-detector-adaptive.json')
    detector = Detector(detector_weights, detector_config, 'cpu')
    head_path = Path('var/artifacts/pear-kiwi-v1/ridge-head.npz')
    head = np.load(head_path)
    classes = head['classes'].tolist()
    weights = MobileNet_V3_Small_Weights.IMAGENET1K_V1
    prep = T.Compose([T.Resize(232), T.CenterCrop(224), T.ToTensor(), T.Normalize(mean=weights.transforms().mean, std=weights.transforms().std)])
    model = mobilenet_v3_small(weights=weights).cpu().eval()
    sets = [
        ('kiwi', Path('var/datasets/kiwi-pear-v8-heldout/kiwi'), ''),
        ('pear', Path('var/datasets/kiwi-pear-v8-heldout/pear'), ''),
        ('orchard', Path('var/datasets/pear640/holdout'), 'test'),
        ('field', Path('var/datasets/positive-field-test'), ''),
        ('field-reviewed', Path('var/datasets/field_holdout/reviewed-v2'), ''),
        ('negative', Path('var/datasets/negative-field-reviewed-v2'), ''),
    ]
    scenes = []
    for name, root, split in sets:
        folder = root/'images'/split
        for path in sorted(folder.iterdir()):
            if path.suffix.lower() not in ('.jpg','.jpeg','.png','.webp'):continue
            scenes.append((name,path,root/'labels'/split/(path.stem+'.txt')))
    scenes.append(('user-regression',Path('/Users/a1/Downloads/images-4.jpeg'),None))
    rows = []
    scene_counts = defaultdict(int)
    with torch.inference_mode():
        for group,path,label in scenes:
            if not path.is_file():continue
            scene_counts[group] += 1
            with Image.open(path) as original:
                image = ImageOps.exif_transpose(original).convert('RGB')
            truth = []
            if label and label.is_file():
                for line in label.read_text().splitlines():
                    category,x,y,w,h = map(float,line.split())
                    if category == 2:
                        truth.append(np.array([x-w/2,y-h/2,x+w/2,y+h/2])*[image.width,image.height,image.width,image.height])
            detections,_ = detector.predict(image)
            candidates = sorted([d for d in detections if d['class_name']=='pear'],key=lambda d:-d['confidence'])
            used = set()
            for candidate in candidates:
                box = np.asarray(candidate['bbox_xyxy'])
                matches = sorted(((iou(box,t),i) for i,t in enumerate(truth) if i not in used),reverse=True)
                matched = bool(matches and matches[0][0]>=.5)
                if matched:used.add(matches[0][1])
                crop = image.crop(tuple(box)).convert('RGB')
                tensor = prep(crop).unsqueeze(0)
                feature = F.adaptive_avg_pool2d(model.features(tensor),1).flatten(1).numpy().astype(np.float64)
                feature = (feature-head['mean'])/head['scale']
                feature /= np.maximum(np.linalg.norm(feature,axis=1,keepdims=True),1e-12)
                score = (feature@head['weights'])[0]
                margin = float(score[classes.index('kiwi')]-score[classes.index('pear')])
                rows.append({'group':group,'file':path.name,'bbox_xyxy':box.tolist(),'detector_confidence':candidate['confidence'],'matched_true_pear':matched,'kiwi_minus_pear_raw_margin':margin})
            print(group,path.name,'pear_candidates',len(candidates),flush=True)
    thresholds = {}
    for threshold in (.15,.30,.45):
        summary = {}
        for group in scene_counts:
            candidates = [r for r in rows if r['group']==group]
            rejected = [r for r in candidates if r['kiwi_minus_pear_raw_margin']>=threshold]
            false_before = {r['file'] for r in candidates if not r['matched_true_pear']}
            false_after = {r['file'] for r in candidates if not r['matched_true_pear'] and r['kiwi_minus_pear_raw_margin']<threshold}
            summary[group] = {'scenes':scene_counts[group],'pear_candidates':len(candidates),'matched_true_pear_candidates':sum(r['matched_true_pear'] for r in candidates),'rejected_candidates':len(rejected),'true_pear_rejected':sum(r['matched_true_pear'] for r in rejected),'wrong_pear_scenes_before':len(false_before),'wrong_pear_scenes_after':len(false_after)}
        thresholds[str(threshold)] = summary
    report = {'method':'Offline only, emitted pear candidates from live-weight adaptive detector; fixed raw kiwi-minus-pear ridge margins .15/.30/.45; no probability calibration or tuning','detector_sha256':hashlib.sha256(detector_weights.read_bytes()).hexdigest(),'detector_config':json.loads(detector_config.read_text()),'head_sha256':hashlib.sha256(head_path.read_bytes()).hexdigest(),'thresholds':thresholds,'candidates':rows,'limitations':['Binary model trained on whole source images; applied crop domain shift is unvalidated.','Off-domain controls include other fruit and sliced/artificial scenes; raw kiwi margin is not calibrated confidence.','Source-heldout duplicate grouping applies to classifier split; detector provenance separate.','True-pear rejection counts only emitted candidates matched one-to-one to GT at IoU>=.5; unmatched candidates are not all known kiwi.','User photo regression only, no fitting; no localization gold boxes and no true pear assumed.','This experiment does not authorize or implement a production veto.']}
    output = Path('ml/reports/pear-kiwi-veto-v1.json')
    output.write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps({'report':str(output),'thresholds':thresholds},indent=2),flush=True)


if __name__ == '__main__':
    main()
