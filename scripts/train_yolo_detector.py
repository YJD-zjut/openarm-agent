#!/usr/bin/env python3
from __future__ import annotations

import argparse
import shutil
import sys
import tempfile
from pathlib import Path

import yaml


REPO_ROOT = Path(__file__).resolve().parents[1]


def summarize_dataset(data_path: Path) -> dict[str, int]:
    cfg = yaml.safe_load(data_path.read_text(encoding="utf-8"))
    dataset_root = resolve_dataset_root(cfg)
    summary: dict[str, int] = {}
    for split in ("train", "val"):
        image_dir = dataset_root / cfg[split]
        label_dir = dataset_root / "labels" / split
        image_stems = {
            p.stem for p in image_dir.iterdir() if p.is_file() and p.suffix.lower() in {".jpg", ".jpeg", ".png"}
        }
        label_stems = {p.stem for p in label_dir.iterdir() if p.is_file() and p.suffix.lower() == ".txt"}
        summary[f"{split}_images"] = len(image_stems)
        summary[f"{split}_labels"] = len(label_stems)
        summary[f"{split}_matched"] = len(image_stems & label_stems)
        summary[f"{split}_missing_labels"] = len(image_stems - label_stems)
        summary[f"{split}_extra_labels"] = len(label_stems - image_stems)
    return summary


def resolve_dataset_root(cfg: dict) -> Path:
    raw_path = cfg["path"]
    raw = Path(raw_path)
    if raw.is_absolute():
        return raw.resolve()
    direct = (REPO_ROOT / raw).resolve()
    if direct.exists():
        return direct
    data_parent = (REPO_ROOT / "datasets").resolve()
    parent_relative = (data_parent / raw).resolve()
    return parent_relative


def create_ultralytics_data_yaml(data_path: Path) -> Path:
    cfg = yaml.safe_load(data_path.read_text(encoding="utf-8"))
    dataset_root = resolve_dataset_root(cfg)
    patched = {
        "path": str(dataset_root),
        "train": cfg["train"],
        "val": cfg["val"],
        "names": cfg["names"],
    }
    if "test" in cfg:
        patched["test"] = cfg["test"]
    tmp_dir = Path(tempfile.mkdtemp(prefix="yolo_data_"))
    patched_path = tmp_dir / "data.yaml"
    patched_path.write_text(yaml.safe_dump(patched, sort_keys=False, allow_unicode=True), encoding="utf-8")
    return patched_path


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", default="datasets/block_yolo/data.yaml")
    parser.add_argument("--weights", default="yolov8n.pt")
    parser.add_argument("--epochs", type=int, default=100)
    parser.add_argument("--imgsz", type=int, default=640)
    parser.add_argument("--batch", type=int, default=16)
    parser.add_argument("--device", default="0")
    parser.add_argument("--project", default="runs/yolo")
    parser.add_argument("--name", default="block_detector_v1")
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--cache", action="store_true")
    parser.add_argument("--patience", type=int, default=30)
    parser.add_argument("--save-period", type=int, default=-1)
    parser.add_argument("--copy-best-to", default="models/yolo/block_detector.pt")
    return parser


def main() -> int:
    args = build_parser().parse_args()

    data_path = (REPO_ROOT / args.data).resolve()
    if not data_path.exists():
        raise SystemExit(f"Missing dataset config: {data_path}")

    summary = summarize_dataset(data_path)
    print("Dataset summary:")
    for key in sorted(summary):
        print(f"  {key}: {summary[key]}")

    try:
        from ultralytics import YOLO
    except ImportError:
        print("\nMissing dependency: ultralytics")
        print("Install it in your training environment first, for example:")
        print("  conda activate lerobot-py312")
        print("  python -m pip install ultralytics")
        return 2

    ultralytics_data_path = create_ultralytics_data_yaml(data_path)
    print(f"Using Ultralytics data config: {ultralytics_data_path}")

    model = YOLO(args.weights)
    results = model.train(
        data=str(ultralytics_data_path),
        epochs=args.epochs,
        imgsz=args.imgsz,
        batch=args.batch,
        device=args.device,
        project=str((REPO_ROOT / args.project).resolve()),
        name=args.name,
        workers=args.workers,
        cache=args.cache,
        patience=args.patience,
        save_period=args.save_period,
    )

    run_dir = Path(getattr(results, "save_dir", "")) if results is not None else None
    if run_dir:
        print(f"Training finished. save_dir={run_dir}")
        best_pt = run_dir / "weights" / "best.pt"
        if best_pt.exists():
            target = (REPO_ROOT / args.copy_best_to).resolve()
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(best_pt, target)
            print(f"Copied best weights to {target}")
        else:
            print("Warning: best.pt not found in run directory.")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
