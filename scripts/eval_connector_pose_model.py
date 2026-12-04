#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
from pathlib import Path

import cv2
import numpy as np
from ultralytics import YOLO


REPO_ROOT = Path(__file__).resolve().parents[1]


def read_label(path: Path, image_shape: tuple[int, int]) -> tuple[int, tuple[float, float]]:
    line = path.read_text(encoding="utf-8").strip().splitlines()[0]
    values = [float(v) for v in line.split()]
    cls = int(values[0])
    h, w = image_shape
    return cls, (values[5] * w, values[6] * h)


def main() -> int:
    parser = argparse.ArgumentParser(description="Evaluate connector YOLO-pose model pixel error.")
    parser.add_argument("--weights", type=Path, default=REPO_ROOT / "runs" / "connector_pose" / "connector_yolov8n_pose" / "weights" / "best.pt")
    parser.add_argument("--dataset", type=Path, default=REPO_ROOT / "datasets" / "connector_yolo_pose")
    parser.add_argument("--split", default="val", choices=["train", "val"])
    parser.add_argument("--output", type=Path, default=REPO_ROOT / "results" / "connector_pose_model_eval.json")
    parser.add_argument("--debug-dir", type=Path, default=REPO_ROOT / "results" / "connector_pose_model_debug")
    parser.add_argument("--conf", type=float, default=0.25)
    args = parser.parse_args()

    model = YOLO(str(args.weights))
    image_dir = args.dataset / "images" / args.split
    label_dir = args.dataset / "labels" / args.split
    args.debug_dir.mkdir(parents=True, exist_ok=True)
    rows = []
    for image_path in sorted(image_dir.glob("*.png")):
        image = cv2.imread(str(image_path))
        if image is None:
            continue
        cls, gt = read_label(label_dir / f"{image_path.stem}.txt", image.shape[:2])
        result = model.predict(source=image, conf=args.conf, verbose=False)[0]
        pred = None
        pred_conf = 0.0
        if result.keypoints is not None and result.boxes is not None and len(result.boxes) > 0:
            classes = result.boxes.cls.cpu().numpy().astype(int)
            confs = result.boxes.conf.cpu().numpy()
            kpts = result.keypoints.xy.cpu().numpy()
            candidates = [(float(conf), kpt[0]) for c, conf, kpt in zip(classes, confs, kpts) if int(c) == cls]
            if candidates:
                pred_conf, pred_xy = max(candidates, key=lambda item: item[0])
                pred = (float(pred_xy[0]), float(pred_xy[1]))
        error = None if pred is None else float(np.linalg.norm(np.asarray(pred) - np.asarray(gt)))
        debug = image.copy()
        cv2.drawMarker(debug, (int(round(gt[0])), int(round(gt[1]))), (0, 255, 255), cv2.MARKER_TILTED_CROSS, 24, 2)
        if pred is not None:
            cv2.drawMarker(debug, (int(round(pred[0])), int(round(pred[1]))), (0, 255, 0), cv2.MARKER_CROSS, 24, 2)
            cv2.putText(debug, f"err={error:.2f}px conf={pred_conf:.2f}", (12, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.75, (0, 255, 0), 2)
        else:
            cv2.putText(debug, "missing prediction", (12, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.75, (0, 0, 255), 2)
        cv2.imwrite(str(args.debug_dir / image_path.name), debug)
        rows.append(
            {
                "image": str(image_path),
                "class_id": cls,
                "gt_px": [float(gt[0]), float(gt[1])],
                "pred_px": None if pred is None else [float(pred[0]), float(pred[1])],
                "confidence": pred_conf,
                "error_px": error,
            }
        )
    errors = np.asarray([r["error_px"] for r in rows if r["error_px"] is not None], dtype=np.float64)
    payload = {
        "weights": str(args.weights),
        "split": args.split,
        "num_images": len(rows),
        "num_predicted": int(errors.size),
        "mean_error_px": float(np.mean(errors)) if errors.size else None,
        "median_error_px": float(np.median(errors)) if errors.size else None,
        "max_error_px": float(np.max(errors)) if errors.size else None,
        "within_3px": int(np.count_nonzero(errors <= 3.0)) if errors.size else 0,
        "within_5px": int(np.count_nonzero(errors <= 5.0)) if errors.size else 0,
        "rows": rows,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    print(f"saved: {args.output}")
    print(f"debug_dir: {args.debug_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
