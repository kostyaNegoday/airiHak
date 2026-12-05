"""Typical edible-portion estimates and conservative visible banana peel colors.

USDA SR Legacy FDC IDs: apple 171688, banana 173944, pear 169118,
orange 169097. Values are per 100 g; portion grams are medium edible portions,
verified against food_portion.csv. These are count estimates, not image weighing.
Peel labels describe visible color only, never spoilage, safety or edibility.
"""
from collections import Counter
import math

import numpy as np
from PIL import Image

NUTRIENTS = {
    'apple': (182, (52, .26, .17, 13.81)),
    'banana': (118, (89, 1.09, .33, 22.84)),
    'pear': (178, (57, .36, .14, 15.23)),
    'orange': (131, (47, .94, .12, 11.75)),
}
FIELDS = ('kcal', 'protein_g', 'fat_g', 'carbs_g')


def _peel_status(image, detection, detections):
    if detection.get('class_name') not in ('banana', 'apple'):
        return 'unknown'
    confidence = detection.get('confidence', 0)
    if not isinstance(confidence, (int, float)) or not math.isfinite(confidence) or confidence < .55:
        return 'unknown'
    try:
        box = list(map(float, detection['bbox_xyxy']))
        if len(box) != 4 or not all(map(math.isfinite, box)):
            return 'unknown'
        x1, y1, x2, y2 = box
        if not (0 <= x1 < x2 <= image.width and 0 <= y1 < y2 <= image.height):
            return 'unknown'
        width, height = x2-x1, y2-y1
        if min(width, height) < 12:
            return 'unknown'
        # Ignore boundary/background pixels, and abstain if another fruit covers the sample.
        central = (x1+.25*width, y1+.25*height, x2-.25*width, y2-.25*height)
        area = (central[2]-central[0])*(central[3]-central[1])
        for other in detections:
            if other is detection:
                continue
            ox1, oy1, ox2, oy2 = map(float, other['bbox_xyxy'])
            overlap = max(0, min(central[2], ox2)-max(central[0], ox1)) * max(0, min(central[3], oy2)-max(central[1], oy1))
            if overlap > .05*area:
                return 'unknown'
        rgb = image.convert('RGB')
        hsv = np.asarray(rgb.crop(central).resize((32, 32)).convert('HSV'), dtype=float)
        whole = np.asarray(rgb.crop((x1, y1, x2, y2)).resize((96, 96)).convert('HSV'), dtype=float)
    except (KeyError, TypeError, ValueError):
        return 'unknown'
    hue, saturation, value = hsv[..., 0]/255, hsv[..., 1]/255, hsv[..., 2]/255
    # Report only pronounced dark patches in an otherwise lit photograph.
    # Darkness alone is not evidence of spoilage in an underexposed image.
    frame = np.asarray(image.convert('RGB').resize((64, 64)).convert('HSV'))[..., 2] / 255
    dark = (whole[..., 2] / 255 < .48) & (whole[..., 1] / 255 > .10)
    if dark.mean() >= .20 and (frame > .55).mean() >= .12:
        return 'suspected_spoilage'
    if detection['class_name'] == 'apple':
        return 'unknown'
    if confidence < .75:
        return 'unknown'
    visible = (saturation >= .40) & (value >= .35) & (value <= .98)
    if visible.mean() < .70:
        return 'unknown'
    green = ((hue >= .20) & (hue <= .43) & visible).sum()/visible.sum()
    yellow = ((hue >= .115) & (hue <= .19) & visible).sum()/visible.sum()
    if green >= .85:
        return 'green_peel'
    if yellow >= .85:
        return 'yellow_peel'
    return 'unknown'


def build_fruit_report(image: Image.Image, detections: list[dict]) -> dict:
    counts = Counter(d.get('class_name') for d in detections if d.get('class_name') in NUTRIENTS)
    rows = []
    total = dict.fromkeys(('mass_g', *FIELDS), 0.0)
    for name, (grams, nutrients) in NUTRIENTS.items():
        if not counts[name]:
            continue
        mass = counts[name]*grams
        values = {'mass_g': mass, **{key: value*mass/100 for key, value in zip(FIELDS, nutrients)}}
        for key, value in values.items():
            total[key] += value
        rows.append({'class_name': name, 'count': counts[name], **{key: round(value, 2) for key, value in values.items()}})
    ordinals = Counter()
    condition = []
    for detection in detections:
        name = detection.get('class_name')
        if name not in NUTRIENTS:
            continue
        ordinals[name] += 1
        condition.append({'class_name': name, 'ordinal': ordinals[name], 'status': _peel_status(image, detection, detections)})
    return {'rows': rows, 'total': {key: round(value, 2) for key, value in total.items()},
            'condition': condition, 'mass_basis': 'usda_typical_edible_portion'}
