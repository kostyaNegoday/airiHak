"""Fine-tune a local YOLO detector with explicit data, seed, device and output path."""
import argparse
import json
import os
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--weights", type=Path, default=Path("var/artifacts/models/yolo11n.pt"))
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--provenance", type=Path, help="Write input audit JSON to a new path outside --out before training")
    parser.add_argument("--epochs", type=int, default=12)
    parser.add_argument("--image-size", type=int, default=416)
    parser.add_argument("--batch", type=int, default=8)
    parser.add_argument("--device", default="cpu")
    parser.add_argument("--seed", type=int, default=1234)
    parser.add_argument("--learning-rate", type=float)
    parser.add_argument("--close-mosaic", type=int, default=10, help="Disable mosaic for the last N epochs")
    parser.add_argument("--save-period", type=int, default=-1, help="Keep an intermediate checkpoint every N epochs")
    parser.add_argument("--freeze", type=int, default=0, help="Freeze the first N model layers")
    args = parser.parse_args()
    if args.freeze < 0:
        parser.error("--freeze must be non-negative")
    if not args.data.is_file() or not args.weights.is_file():
        parser.error("--data and --weights must be existing local files")
    if args.out.exists():
        parser.error("--out must be a new directory")
    if args.provenance:
        if args.provenance.resolve().is_relative_to(args.out.resolve()):
            parser.error("--provenance must be outside the new --out directory")
        if args.provenance.exists():
            parser.error("--provenance must be a new file")
    os.environ.setdefault("PYTORCH_ENABLE_MPS_FALLBACK", "1")
    os.environ["YOLO_AUTOINSTALL"] = "false"
    os.environ["YOLO_OFFLINE"] = "true"
    from ultralytics import YOLO, settings

    settings.update({"sync": False})
    if args.provenance:
        from scripts.training_provenance import training_manifest

        manifest = training_manifest(args.data, args.weights)
        args.provenance.parent.mkdir(parents=True, exist_ok=True)
        with args.provenance.open("x") as stream:
            json.dump(manifest, stream, indent=2)
            stream.write("\n")
    model = YOLO(str(args.weights.resolve()), task="detect")
    optimizer = {"optimizer": "AdamW", "lr0": args.learning_rate, "warmup_epochs": 1.0} if args.learning_rate else {}
    model.train(
        data=str(args.data.resolve()), project=str(args.out.parent.resolve()), name=args.out.name,
        epochs=args.epochs, imgsz=args.image_size, batch=args.batch, device=args.device,
        seed=args.seed, workers=0, amp=False, patience=8, cache=False,
        save=True, save_period=args.save_period, close_mosaic=args.close_mosaic, freeze=args.freeze,
        plots=False, deterministic=args.device != "mps", **optimizer,
    )


if __name__ == "__main__":
    main()
