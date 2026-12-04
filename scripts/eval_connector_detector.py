#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import cv2
import numpy as np

REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_ROOT = REPO_ROOT / "src"
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))

from perception.connector_detector import detect_connector, draw_connector_detection  # noqa: E402


def load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def eval_label(root: Path, label: str, debug_dir: Path) -> dict:
    rows = []
    debug_dir.mkdir(parents=True, exist_ok=True)
    for path in sorted((root / label).glob("*.json")):
        sample = load_json(path)
        image = cv2.imread(sample["rgb_path"])
        depth = np.load(sample["depth_npy_path"])
        gt = tuple(int(v) for v in sample["connector_center_px"])
        # Offline MVP: use a click-centered ROI to test connector localization without background
        # false positives. Online version should pass YOLO block bbox here.
        roi_size = 90
        roi = (gt[0] - roi_size // 2, gt[1] - roi_size // 2, roi_size, roi_size)
        det = detect_connector(
            image,
            depth,
            label=label,
            depth_scale=float(sample.get("depth_scale", 0.001)),
            roi_xywh=roi,
        )
        pred = np.asarray(det.center_px, dtype=np.float64)
        gt_np = np.asarray(gt, dtype=np.float64)
        error = float(np.linalg.norm(pred - gt_np))
        rows.append(
            {
                "sample": str(path),
                "gt_px": [int(v) for v in gt],
                "pred_px": [int(det.center_px[0]), int(det.center_px[1])],
                "error_px": error,
                "depth_m": det.depth_m,
                "confidence": det.confidence,
                "method": det.method,
                "debug": det.debug,
            }
        )
        debug = draw_connector_detection(image, det, gt=gt)
        cv2.imwrite(str(debug_dir / f"{path.stem}_debug.png"), debug)
    errors = np.asarray([r["error_px"] for r in rows], dtype=np.float64)
    return {
        "label": label,
        "count": len(rows),
        "mean_error_px": float(np.mean(errors)) if errors.size else None,
        "median_error_px": float(np.median(errors)) if errors.size else None,
        "max_error_px": float(np.max(errors)) if errors.size else None,
        "within_5px": int(np.count_nonzero(errors <= 5.0)) if errors.size else 0,
        "within_10px": int(np.count_nonzero(errors <= 10.0)) if errors.size else 0,
        "rows": rows,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Evaluate baseline connector detector against clicked labels.")
    parser.add_argument("--root", type=Path, default=REPO_ROOT / "datasets" / "connector_keypoints")
    parser.add_argument("--output", type=Path, default=REPO_ROOT / "results" / "connector_detector_eval.json")
    parser.add_argument("--debug-dir", type=Path, default=REPO_ROOT / "results" / "connector_detector_debug")
    args = parser.parse_args()

    result = {
        "root": str(args.root),
        "labels": {
            label: eval_label(args.root, label, args.debug_dir / label)
            for label in ("red_peg", "blue_hole")
        },
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    print(f"saved: {args.output}")
    print(f"debug_dir: {args.debug_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
