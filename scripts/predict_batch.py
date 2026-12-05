"""Run the pinned detector on a photo directory and save one result per input."""
import argparse
import hashlib
import json
from pathlib import Path
from statistics import median

from backend.detection import analyze_image
from ml.detector import Detector, ImageError

ROOT = Path(__file__).resolve().parents[1]
MIME = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png"}


def sha256(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("images", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--weights", type=Path, default=ROOT / "var/artifacts/models/fruit-detector.pt")
    parser.add_argument("--config", type=Path, help="Defaults to the configuration in the model manifest")
    parser.add_argument("--model-manifest", type=Path, default=ROOT / "ml/model-release.json")
    parser.add_argument("--device", default="cpu")
    args = parser.parse_args()
    if not args.images.is_dir():
        parser.error("Input must be an image directory")
    manifest = json.loads(args.model_manifest.read_text())
    config = args.config or (ROOT / manifest.get("config", "ml/fruit-detector-v1.json"))
    for name in ("sha256", "config_sha256"):
        if not manifest.get(name):
            parser.error(f"Model manifest lacks {name}")
    if sha256(args.weights) != manifest["sha256"] or sha256(config) != manifest["config_sha256"]:
        parser.error("Weights or configuration do not match the model manifest")
    paths = sorted(path for path in args.images.rglob("*")
                   if path.is_file() and path.suffix.lower() in MIME)
    if not paths:
        parser.error("No JPEG or PNG files found")
    detector = Detector(args.weights, config, args.device)
    items = []
    durations = []
    for path in paths:
        relative = str(path.relative_to(args.images))
        try:
            if path.stat().st_size > 15_728_640:
                raise ImageError(413, "upload_too_large", "File exceeds 15 MiB")
            image, detections, counts, info = analyze_image(detector, path.read_bytes(),
                                                            MIME[path.suffix.lower()], 25_000_000)
        except (ImageError, OSError) as exc:
            code = exc.code if isinstance(exc, ImageError) else "unreadable_file"
            items.append({"file": relative, "error": {"code": code}})
            continue
        durations.append(info["duration_ms"])
        items.append({"file": relative, "image": {"width": image.width, "height": image.height},
                      "counts": counts, "detections": detections})
    summary = {"total_images": len(paths), "processed": len(durations),
               "failed": len(paths) - len(durations),
               "median_detector_ms": median(durations) if durations else None}
    report = {"schema_version": 1, "model": manifest, "summary": summary, "items": items}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x") as stream:
        json.dump(report, stream, ensure_ascii=False, indent=2)
        stream.write("\n")
    print(json.dumps(summary, ensure_ascii=False))
    raise SystemExit(1 if summary["failed"] else 0)


if __name__ == "__main__":
    main()
