#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path

import yaml


REPO_ROOT = Path(__file__).resolve().parents[1]


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser()
    parser.add_argument("--weights", default="models/yolo/block_detector.pt")
    parser.add_argument("--data", default="datasets/block_yolo/data.yaml")
    parser.add_argument("--split", default="val", choices=["train", "val", "test"])
    parser.add_argument("--imgsz", type=int, default=640)
    parser.add_argument("--batch", type=int, default=16)
    parser.add_argument("--device", default="0")
    parser.add_argument("--project", default="runs/yolo")
    parser.add_argument("--name", default="block_detector_eval")
    parser.add_argument("--save-json", action="store_true")
    return parser


def summarize_split(data_path: Path, split: str) -> dict[str, int]:
    cfg = yaml.safe_load(data_path.read_text(encoding="utf-8"))
    dataset_root = resolve_dataset_root(cfg)
    image_dir = dataset_root / cfg[split]
    label_dir = dataset_root / "labels" / split
    image_stems = {
        p.stem for p in image_dir.iterdir() if p.is_file() and p.suffix.lower() in {".jpg", ".jpeg", ".png"}
    }
    label_stems = {p.stem for p in label_dir.iterdir() if p.is_file() and p.suffix.lower() == ".txt"}
    return {
        "images": len(image_stems),
        "labels": len(label_stems),
        "matched": len(image_stems & label_stems),
        "missing_labels": len(image_stems - label_stems),
        "extra_labels": len(label_stems - image_stems),
    }


def resolve_dataset_root(cfg: dict) -> Path:
    raw_path = cfg["path"]
    raw = Path(raw_path)
    if raw.is_absolute():
        return raw.resolve()
    direct = (REPO_ROOT / raw).resolve()
    if direct.exists():
        return direct
    data_parent = (REPO_ROOT / "datasets").resolve()
    return (data_parent / raw).resolve()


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


def main() -> int:
    args = build_parser().parse_args()

    data_path = (REPO_ROOT / args.data).resolve()
    weights_path = (REPO_ROOT / args.weights).resolve()
    if not data_path.exists():
        raise SystemExit(f"Missing dataset config: {data_path}")
    if not weights_path.exists():
        raise SystemExit(f"Missing weights: {weights_path}")

    summary = summarize_split(data_path, args.split)
    print(f"Dataset summary for split={args.split}:")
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

    model = YOLO(str(weights_path))
    results = model.val(
        data=str(ultralytics_data_path),
        split=args.split,
        imgsz=args.imgsz,
        batch=args.batch,
        device=args.device,
        project=str((REPO_ROOT / args.project).resolve()),
        name=args.name,
        save_json=args.save_json,
    )

    metrics = {
        "map50": getattr(getattr(results, "box", None), "map50", None),
        "map50_95": getattr(getattr(results, "box", None), "map", None),
        "mp": getattr(getattr(results, "box", None), "mp", None),
        "mr": getattr(getattr(results, "box", None), "mr", None),
    }
    print(json.dumps(metrics, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
