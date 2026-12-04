#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import random
import shutil
from pathlib import Path

import cv2
import numpy as np
import yaml


REPO_ROOT = Path(__file__).resolve().parents[1]
LABELS = ["red_peg", "blue_side_hole"]


def color_mask(image: np.ndarray, label: str) -> np.ndarray:
    hsv = cv2.cvtColor(image, cv2.COLOR_BGR2HSV)
    if label == "red_peg":
        mask = cv2.inRange(hsv, np.array([0, 60, 35]), np.array([12, 255, 255]))
        mask |= cv2.inRange(hsv, np.array([165, 60, 35]), np.array([179, 255, 255]))
    elif label == "blue_side_hole":
        mask = cv2.inRange(hsv, np.array([85, 45, 25]), np.array([135, 255, 255]))
    else:
        raise ValueError(label)
    kernel = np.ones((3, 3), np.uint8)
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel)
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel, iterations=2)
    return mask


def bbox_from_mask_or_point(image: np.ndarray, label: str, point: tuple[int, int]) -> tuple[int, int, int, int]:
    mask = color_mask(image, label)
    count, labels, stats, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)
    px, py = point
    candidates = []
    for idx in range(1, count):
        x, y, w, h, area = [int(v) for v in stats[idx]]
        if area < 50:
            continue
        contains = x - 8 <= px <= x + w + 8 and y - 8 <= py <= y + h + 8
        dist = 0.0
        if not contains:
            cx, cy = x + w * 0.5, y + h * 0.5
            dist = float((cx - px) ** 2 + (cy - py) ** 2)
        candidates.append((not contains, dist, x, y, w, h))
    if candidates:
        _, _, x, y, w, h = sorted(candidates)[0]
        pad = 10
        x1 = max(0, x - pad)
        y1 = max(0, y - pad)
        x2 = min(image.shape[1] - 1, x + w + pad)
        y2 = min(image.shape[0] - 1, y + h + pad)
        return x1, y1, max(2, x2 - x1), max(2, y2 - y1)
    size = 80
    x1 = max(0, px - size // 2)
    y1 = max(0, py - size // 2)
    x2 = min(image.shape[1] - 1, px + size // 2)
    y2 = min(image.shape[0] - 1, py + size // 2)
    return x1, y1, max(2, x2 - x1), max(2, y2 - y1)


def yolo_line(class_id: int, image_shape: tuple[int, int], bbox: tuple[int, int, int, int], point: tuple[int, int]) -> str:
    h, w = image_shape
    x, y, bw, bh = bbox
    cx = (x + bw * 0.5) / w
    cy = (y + bh * 0.5) / h
    nw = bw / w
    nh = bh / h
    kx = point[0] / w
    ky = point[1] / h
    visible = 2
    return f"{class_id} {cx:.8f} {cy:.8f} {nw:.8f} {nh:.8f} {kx:.8f} {ky:.8f} {visible}"


def load_samples(root: Path) -> list[dict]:
    samples = []
    for label in LABELS:
        for path in sorted((root / label).glob("*.json")):
            payload = json.loads(path.read_text(encoding="utf-8"))
            payload["_label"] = label
            payload["_json"] = str(path)
            samples.append(payload)
    return samples


def main() -> int:
    parser = argparse.ArgumentParser(description="Export clicked connector samples to YOLO pose dataset.")
    parser.add_argument("--input-root", type=Path, default=REPO_ROOT / "datasets" / "connector_keypoints")
    parser.add_argument("--output-root", type=Path, default=REPO_ROOT / "datasets" / "connector_yolo_pose")
    parser.add_argument("--val-ratio", type=float, default=0.2)
    parser.add_argument("--seed", type=int, default=7)
    args = parser.parse_args()

    samples = load_samples(args.input_root)
    samples = [s for s in samples if s["_label"] in LABELS]
    random.Random(args.seed).shuffle(samples)
    val_count = max(1, int(round(len(samples) * args.val_ratio)))
    split_by_json = {s["_json"]: ("val" if idx < val_count else "train") for idx, s in enumerate(samples)}

    for split in ["train", "val"]:
        (args.output_root / "images" / split).mkdir(parents=True, exist_ok=True)
        (args.output_root / "labels" / split).mkdir(parents=True, exist_ok=True)

    manifest = []
    for sample in samples:
        label = sample["_label"]
        class_id = LABELS.index(label)
        split = split_by_json[sample["_json"]]
        src_img = Path(sample["rgb_path"])
        image = cv2.imread(str(src_img))
        if image is None:
            raise RuntimeError(f"Failed to read image: {src_img}")
        point = tuple(int(v) for v in sample["connector_center_px"])
        bbox = bbox_from_mask_or_point(image, label, point)
        stem = f"{label}_{Path(sample['_json']).stem}"
        dst_img = args.output_root / "images" / split / f"{stem}.png"
        dst_label = args.output_root / "labels" / split / f"{stem}.txt"
        shutil.copy2(src_img, dst_img)
        dst_label.write_text(yolo_line(class_id, image.shape[:2], bbox, point) + "\n", encoding="utf-8")
        manifest.append({"split": split, "label": label, "image": str(dst_img), "annotation": str(dst_label), "bbox_xywh": bbox, "point": point})

    data_yaml = {
        "path": str(args.output_root),
        "train": "images/train",
        "val": "images/val",
        "kpt_shape": [1, 3],
        "names": {idx: name for idx, name in enumerate(LABELS)},
    }
    (args.output_root / "data.yaml").write_text(yaml.safe_dump(data_yaml, sort_keys=False), encoding="utf-8")
    (args.output_root / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"samples: {len(samples)} train={len(samples)-val_count} val={val_count}")
    print(f"saved: {args.output_root / 'data.yaml'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
