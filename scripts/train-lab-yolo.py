#!/usr/bin/env python3
"""
Custom local YOLOv8-seg dataset scaffold & training pipeline for Cyber-Lab bench tools/boards (Phase 3.3).

Usage:
  python scripts/train-lab-yolo.py --init-dataset [--dataset-dir artifacts/vision_dataset]
  python scripts/train-lab-yolo.py --validate [--dataset-dir artifacts/vision_dataset]
  python scripts/train-lab-yolo.py --train [--base-model yolov8n-seg.pt] [--epochs 50] [--name cyberlab-bench-seg]
"""
from __future__ import annotations

import argparse
import json
import pathlib
import shutil
import sys

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
DEFAULT_DATASET_DIR = REPO_ROOT / "artifacts" / "vision_dataset"
DEFAULT_CLASSES_YAML = REPO_ROOT / "models" / "vision" / "lab_classes.yaml"
MODELS_OUT_DIR = REPO_ROOT / "models" / "vision"


def load_class_names(classes_yaml: pathlib.Path = DEFAULT_CLASSES_YAML) -> dict[int, str]:
    import yaml

    if not classes_yaml.is_file():
        return {0: "esp32_board", 1: "tool"}
    data = yaml.safe_load(classes_yaml.read_text(encoding="utf-8")) or {}
    raw_names = data.get("names") or {}
    if isinstance(raw_names, list):
        return {i: str(v) for i, v in enumerate(raw_names)}
    return {int(k): str(v) for k, v in raw_names.items()}


def init_dataset(dataset_dir: pathlib.Path, classes_yaml: pathlib.Path = DEFAULT_CLASSES_YAML) -> dict:
    """Create YOLO-seg directory layout and dataset.yaml without overwriting existing images/labels."""
    import yaml

    names = load_class_names(classes_yaml)
    for sub in ("images/train", "images/val", "labels/train", "labels/val"):
        (dataset_dir / sub).mkdir(parents=True, exist_ok=True)

    dataset_yaml = dataset_dir / "dataset.yaml"
    cfg = {
        "path": str(dataset_dir.resolve()),
        "train": "images/train",
        "val": "images/val",
        "nc": len(names),
        "names": names,
    }
    dataset_yaml.write_text(yaml.safe_dump(cfg, sort_keys=False), encoding="utf-8")
    return {
        "ok": True,
        "dataset_dir": str(dataset_dir),
        "dataset_yaml": str(dataset_yaml),
        "class_count": len(names),
    }


def validate_dataset(dataset_dir: pathlib.Path) -> dict:
    """Inspect dataset directory counts and report readiness for training."""
    yaml_path = dataset_dir / "dataset.yaml"
    img_exts = {".jpg", ".jpeg", ".png", ".webp"}
    train_imgs = [p for p in (dataset_dir / "images" / "train").glob("*") if p.suffix.lower() in img_exts] if (dataset_dir / "images" / "train").is_dir() else []
    val_imgs = [p for p in (dataset_dir / "images" / "val").glob("*") if p.suffix.lower() in img_exts] if (dataset_dir / "images" / "val").is_dir() else []
    train_lbls = list((dataset_dir / "labels" / "train").glob("*.txt")) if (dataset_dir / "labels" / "train").is_dir() else []
    val_lbls = list((dataset_dir / "labels" / "val").glob("*.txt")) if (dataset_dir / "labels" / "val").is_dir() else []

    errors = []
    if not yaml_path.is_file():
        errors.append("dataset.yaml missing (run --init-dataset first)")
    if len(train_imgs) == 0:
        errors.append("No training images found under images/train/")
    if len(train_lbls) == 0:
        errors.append("No training labels (.txt) found under labels/train/")
    return {
        "ready": len(errors) == 0,
        "dataset_dir": str(dataset_dir),
        "counts": {
            "train_images": len(train_imgs),
            "train_labels": len(train_lbls),
            "val_images": len(val_imgs),
            "val_labels": len(val_lbls),
        },
        "errors": errors,
    }


def train_model(
    dataset_dir: pathlib.Path,
    base_model: str = "yolov8n-seg.pt",
    epochs: int = 50,
    imgsz: int = 640,
    name: str = "cyberlab-bench-seg",
) -> dict:
    """Fine-tune Ultralytics YOLOv8-seg on the local dataset and export best.pt to models/vision/."""
    status = validate_dataset(dataset_dir)
    if not status["ready"]:
        return {"ok": False, "error": "; ".join(status["errors"]), "status": status}
    try:
        from ultralytics import YOLO
    except ImportError:
        return {"ok": False, "error": "ultralytics is not installed (pip install ultralytics)"}

    model = YOLO(base_model)
    project_dir = REPO_ROOT / "artifacts" / "vision_runs"
    results = model.train(
        data=str(dataset_dir / "dataset.yaml"),
        epochs=epochs,
        imgsz=imgsz,
        project=str(project_dir),
        name=name,
        exist_ok=True,
    )
    save_dir = pathlib.Path(getattr(results, "save_dir", project_dir / name))
    best_pt = save_dir / "weights" / "best.pt"
    if not best_pt.is_file():
        return {"ok": False, "error": f"Training finished but best.pt not found at {best_pt}"}
    MODELS_OUT_DIR.mkdir(parents=True, exist_ok=True)
    safe_name = name if name.endswith(".pt") else f"{name}.pt"
    dest = MODELS_OUT_DIR / safe_name
    shutil.copy2(best_pt, dest)
    return {
        "ok": True,
        "exported_model": str(dest.relative_to(REPO_ROOT)),
        "size_mb": round(dest.stat().st_size / (1024 * 1024), 2),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Cyber-Lab custom YOLOv8-seg training helper.")
    parser.add_argument("--dataset-dir", default=str(DEFAULT_DATASET_DIR), help="Dataset directory (default: artifacts/vision_dataset)")
    parser.add_argument("--init-dataset", action="store_true", help="Create YOLO-seg directory scaffold & dataset.yaml")
    parser.add_argument("--validate", action="store_true", help="Check dataset counts & training readiness")
    parser.add_argument("--train", action="store_true", help="Train YOLOv8-seg and export to models/vision/<name>.pt")
    parser.add_argument("--base-model", default="yolov8n-seg.pt")
    parser.add_argument("--epochs", type=int, default=50)
    parser.add_argument("--imgsz", type=int, default=640)
    parser.add_argument("--name", default="cyberlab-bench-seg")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()

    dataset_dir = pathlib.Path(args.dataset_dir)
    if args.init_dataset:
        res = init_dataset(dataset_dir)
    elif args.validate:
        res = validate_dataset(dataset_dir)
    elif args.train:
        res = train_model(dataset_dir, base_model=args.base_model, epochs=args.epochs, imgsz=args.imgsz, name=args.name)
    else:
        parser.print_help()
        return 0

    if args.json:
        print(json.dumps(res, indent=2))
    else:
        print(json.dumps(res, indent=2))
    return 0 if res.get("ok", res.get("ready", True)) else 1


if __name__ == "__main__":
    sys.exit(main())
