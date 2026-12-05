"""Frozen MobileNet + masked skin HSV ridge; BananaID train, Sapek test only.

The Sapek course-project test set has explicit unripe/ripe/overripe/rotten folders.
Only the three maturity folders are evaluated; rotten is excluded (not a maturity
stage). The model is fit on BananaID training groups only, with settings fixed here;
no Sapek test data is used for model selection. Uses 96px inputs to keep CPU inference
compact. Color descriptor uses a saturation mask to reduce near-neutral backgrounds.
"""

from __future__ import annotations
import argparse
import hashlib
import io
import json
import zipfile
from collections import Counter
from pathlib import Path
import numpy as np
from PIL import Image

CLASSES = ("green", "half-ripe", "ripe", "overripe")
BM = {0: "half-ripe", 1: "overripe", 2: "ripe", 3: "green"}
SM = {"unripe": "green", "ripe": "ripe", "overripe": "overripe"}


def getbytes(v):
    return (
        v["bytes"]
        if isinstance(v, dict) and v.get("bytes") is not None
        else Path(v["path"]).read_bytes()
    )


def dhash(data):
    with Image.open(io.BytesIO(data)) as im:
        a = np.asarray(im.convert("L").resize((9, 8), Image.Resampling.BILINEAR))
    return sum(
        int(a[y, x] > a[y, x + 1]) << (y * 8 + x) for y in range(8) for x in range(8)
    )


def hsv_features(data):
    with Image.open(io.BytesIO(data)) as im:
        a = (
            np.asarray(
                im.convert("RGB").resize((96, 96), Image.Resampling.BILINEAR),
                dtype=np.float32,
            )
            / 255.0
        )
    mx = a.max(2)
    mn = a.min(2)
    d = mx - mn
    h = np.zeros_like(mx)
    sel = d > 1e-6
    r, g, b = a[:, :, 0], a[:, :, 1], a[:, :, 2]
    idx = sel & (mx == r)
    h[idx] = ((g[idx] - b[idx]) / d[idx]) % 6
    idx = sel & (mx == g)
    h[idx] = (b[idx] - r[idx]) / d[idx] + 2
    idx = sel & (mx == b)
    h[idx] = (r[idx] - g[idx]) / d[idx] + 4
    h /= 6.0
    s = np.divide(d, mx, out=np.zeros_like(d), where=mx > 1e-6)
    v = mx
    # Saturation mask suppresses white/gray backdrop; retain skin low-saturation tails via fallback.
    mask = (s >= 0.14) & (v >= 0.10) & (v <= 0.98)
    if mask.sum() < 32:
        mask = np.ones(s.shape, dtype=bool)

    def hist(x, bins, rng):
        z, _ = np.histogram(x[mask], bins=bins, range=rng)
        return z.astype(np.float32) / max(z.sum(), 1)

    return np.concatenate(
        [
            hist(h, 18, (0, 1)),
            hist(s, 8, (0, 1)),
            hist(v, 8, (0, 1)),
            np.array(
                [
                    s[mask].mean(),
                    s[mask].std(),
                    v[mask].mean(),
                    v[mask].std(),
                    float(mask.mean()),
                ],
                np.float32,
            ),
        ]
    )


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "--data-dir", type=Path, default=Path("var/datasets/banana-maturity")
    )
    ap.add_argument(
        "--zip",
        type=Path,
        default=Path("var/datasets/banana-maturity/sapek007/data.zip"),
    )
    ap.add_argument("--seed", type=int, default=314159)
    ap.add_argument("--batch-size", type=int, default=32)
    args = ap.parse_args()
    import pyarrow.parquet as pq
    import torch
    import torch.nn.functional as F
    from torchvision.models import mobilenet_v3_small, MobileNet_V3_Small_Weights

    torch.set_num_threads(2)
    weights = MobileNet_V3_Small_Weights.IMAGENET1K_V1
    # Training/inference transform fixed at 96px (same ImageNet normalization; no external tuning).
    from torchvision import transforms as T

    prep = T.Compose(
        [
            T.Resize(104),
            T.CenterCrop(96),
            T.ToTensor(),
            T.Normalize(mean=weights.transforms().mean, std=weights.transforms().std),
        ]
    )
    model = mobilenet_v3_small(weights=weights).cpu().eval()
    tab = pq.read_table(args.data_dir / "bananaid.parquet").to_pylist()
    src = []
    for row in tab:
        b = getbytes(row["image"])
        src.append(
            {
                "bytes": b,
                "label": BM[int(row["label"])],
                "sha": hashlib.sha256(b).hexdigest(),
                "dh": dhash(b),
            }
        )
    with zipfile.ZipFile(args.zip) as z:
        test = []
        rotten_count = 0
        for info in z.infolist():
            if info.filename.startswith("test/rotten/") and not info.is_dir():
                rotten_count += 1
            parts = info.filename.split("/")
            if (
                len(parts) < 3
                or parts[0] != "test"
                or parts[1] not in SM
                or info.is_dir()
            ):
                continue
            b = z.read(info)
            test.append(
                {
                    "bytes": b,
                    "label": SM[parts[1]],
                    "folder": parts[1],
                    "name": info.filename,
                    "sha": hashlib.sha256(b).hexdigest(),
                    "dh": dhash(b),
                }
            )
    # Deterministic exact-SHA group split within BananaID classes.
    tr = []
    dev = []
    for c in CLASSES:
        by = {}
        for i, r in enumerate(src):
            if r["label"] == c:
                by.setdefault(r["sha"], []).append(i)
        groups = sorted(
            by.values(),
            key=lambda g: hashlib.sha256(
                (str(args.seed) + src[g[0]]["sha"]).encode()
            ).hexdigest(),
        )
        n = max(1, round(0.2 * len(groups)))
        hold = {i for g in groups[:n] for i in g}
        dev += sorted(hold)
        tr += [i for g in groups[n:] for i in g]
    # Include external test only when no exact or one-bit dHash match to BananaID TRAIN images.
    trhash = [(src[i]["sha"], src[i]["dh"]) for i in tr]
    keep = []
    excluded = []
    for i, r in enumerate(test):
        dist = min((r["dh"] ^ d).bit_count() for _, d in trhash)
        exact = any(r["sha"] == s for s, _ in trhash)
        (excluded if exact or dist <= 1 else keep).append(i)
    # Compact HSV descriptor for every source/test photo.
    H = np.asarray([hsv_features(r["bytes"]) for r in src], dtype=np.float64)
    Q = np.asarray([hsv_features(r["bytes"]) for r in test], dtype=np.float64)

    # Frozen pretrained feature extraction at 96px.
    def embed(records):
        out = []
        with torch.inference_mode():
            for st in range(0, len(records), args.batch_size):
                xx = []
                for r in records[st : st + args.batch_size]:
                    with Image.open(io.BytesIO(r["bytes"])) as im:
                        xx.append(prep(im.convert("RGB")))
                out.extend(
                    F.adaptive_avg_pool2d(model.features(torch.stack(xx)), 1)
                    .flatten(1)
                    .numpy()
                    .astype("float32")
                )
        return np.asarray(out, dtype=np.float64)

    E = embed(src)
    V = embed(test)
    X = np.concatenate([E, H], axis=1)
    Z = np.concatenate([V, Q], axis=1)
    mean = X[tr].mean(0)
    scale = np.maximum(X[tr].std(0), 1e-6)
    x = (X[tr] - mean) / scale
    x /= np.maximum(np.linalg.norm(x, axis=1, keepdims=True), 1e-12)
    y = np.asarray([CLASSES.index(src[i]["label"]) for i in tr])
    YY = np.full((len(y), 4), -1.0)
    YY[np.arange(len(y)), y] = 1.0
    W = np.linalg.solve(x.T @ x + np.eye(x.shape[1]), x.T @ YY)

    def metrics(ids, feat, records, subset_label=False):
        if len(ids) == 0:
            return None
        xx = (feat[ids] - mean) / scale
        xx /= np.maximum(np.linalg.norm(xx, axis=1, keepdims=True), 1e-12)
        pred = (xx @ W).argmax(1)
        truth = np.asarray([CLASSES.index(records[i]["label"]) for i in ids])
        cm = np.zeros((4, 4), int)
        for a, b in zip(truth, pred):
            cm[a, b] += 1
        recalls = [
            float(cm[k, k] / cm[k].sum()) if cm[k].sum() else None for k in range(4)
        ]
        return {
            "n": len(ids),
            "accuracy": float(np.mean(pred == truth)),
            "macro_recall": float(np.mean([r for r in recalls if r is not None])),
            "confusion_true_rows_predicted_columns": cm.tolist(),
            "per_class_recall": dict(zip(CLASSES, recalls)),
        }

    internal = metrics(np.asarray(dev), X, src)
    external = metrics(np.asarray(keep), Z, test)
    report = {
        "training_source": {
            "dataset": "InriaXagriscienceFM/bananaid_classification",
            "revision": "19c13248aca96e9000f7357ec64bc17a22815f9e",
            "license": "CC BY 4.0",
            "rows": len(src),
            "label_counts": dict(Counter(r["label"] for r in src)),
        },
        "test_source": {
            "dataset": "Sapek007/banana-ripeness",
            "revision": "1ae50a4e9ffa7c026dfcea4daf7df88b06770b5c",
            "license": "CC BY 4.0 (per dataset card)",
            "provenance": "Course-project release sourced from Roboflow, as stated in card; less established than BananaImageBD. Test split retained, no random resplitting.",
            "zip_bytes": args.zip.stat().st_size,
        },
        "mapping": {
            "unripe": "green",
            "ripe": "ripe",
            "overripe": "overripe",
            "rotten": "excluded, not a maturity stage",
            "BananaID Half_Ripe": "half-ripe, model output retained; mismatch with 3-class test is counted as incorrect.",
        },
        "procedure": "Fit one four-class alpha=1 linear ridge head on BananaID training groups only. Feature vector concatenates frozen ImageNet MobileNetV3-small pooled features (96px) with HSV histograms from a saturation/value mask and summary stats. Input resolution, mask threshold, scaling, and alpha fixed before scoring test; no third-source test used in model selection.",
        "split": {
            "seed": args.seed,
            "bananaid_train_counts": dict(Counter(src[i]["label"] for i in tr)),
            "bananaid_dev_counts": dict(Counter(src[i]["label"] for i in dev)),
            "sapek_test_counts_included": dict(Counter(r["label"] for r in test)),
            "sapek_rotten_test_images_excluded_from_evaluation": rotten_count,
            "sapek_exact_or_dhash_le1_overlaps_with_bananaid_train_excluded": len(
                excluded
            ),
            "sapek_test_images_scored": len(keep),
        },
        "bananaid_internal_dev": internal,
        "sapek_independent_test": external,
        "limitations": [
            "Labels are provided by source dataset and were not manually reviewed.",
            "Sapek release is course-project/Roboflow derived; possible source overlap with BananaID not established beyond exact and dHash distance <=1.",
            "The test evaluates three classes only; half-ripe remains a model output and is incorrect when predicted for any of the three.",
            "Overripe is a maturity stage, not spoilage; rotten folder is excluded. No safety claims or confidence calibration.",
        ],
    }
    out = args.data_dir / "sapek-evaluation.json"
    out.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n")
    np.savez_compressed(
        args.data_dir / "sapek-linear-ridge-head.npz",
        mean=mean,
        scale=scale,
        weights=W,
        classes=np.asarray(CLASSES),
        metadata=np.asarray(["mnetv3-small-imagenet1k-v1+masked-hsv-96px"]),
    )
    print(
        json.dumps(
            {
                "report": str(out),
                "external": external,
                "internal_dev": internal,
                "test_counts": report["split"]["sapek_test_counts_included"],
                "excluded_overlap": len(excluded),
            },
            indent=2,
        ),
        flush=True,
    )


if __name__ == "__main__":
    main()
