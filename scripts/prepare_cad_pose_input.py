#!/usr/bin/env python3
from __future__ import annotations

import argparse
from datetime import datetime
import json
import shutil
import sys
from pathlib import Path

import cv2
import numpy as np

REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_ROOT = REPO_ROOT / "src"
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from perception.cad_pose_backend import RGBDMaskPoseInput  # noqa: E402
from scripts.estimate_block_pointcloud import RGBDCapture, build_detector, load_yaml  # noqa: E402


def now_stamp() -> str:
    return datetime.now().strftime("%Y%m%d_%H%M%S_%f")


def make_bbox_mask(shape: tuple[int, int], bbox: list[float], margin_ratio: float) -> np.ndarray:
    height, width = shape
    x, y, w, h = [float(v) for v in bbox]
    margin = margin_ratio * max(w, h)
    x0 = max(0, int(round(x - margin)))
    y0 = max(0, int(round(y - margin)))
    x1 = min(width, int(round(x + w + margin)))
    y1 = min(height, int(round(y + h + margin)))
    mask = np.zeros((height, width), dtype=np.uint8)
    mask[y0:y1, x0:x1] = 255
    return mask


def draw_preview(
    image: np.ndarray,
    detection: dict | None,
    mask: np.ndarray | None,
    block: str,
    *,
    manual_roi_enabled: bool = False,
) -> np.ndarray:
    preview = image.copy()
    if mask is not None:
        preview[mask > 0] = (0.55 * preview[mask > 0] + 0.45 * np.asarray([0, 255, 255])).astype(np.uint8)
    if detection and detection.get("visible", False):
        x, y, w, h = [int(round(v)) for v in detection["bbox"]]
        conf = float(detection.get("confidence", 0.0))
        cv2.rectangle(preview, (x, y), (x + w, y + h), (40, 220, 40), 2)
        cv2.putText(
            preview,
        f"{block} conf={conf:.2f}",
            (max(8, x), max(24, y - 8)),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.62,
            (40, 220, 40),
            2,
        )
    cv2.putText(
        preview,
        (
            "CAD pose input | s save | r manual ROI | q/Esc quit | no robot motion"
            if manual_roi_enabled
            else "CAD pose input | s save package | q/Esc quit | no robot motion"
        ),
        (12, 28),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.62,
        (30, 220, 30),
        2,
    )
    return preview


def load_cad_model_config() -> dict:
    cfg = load_yaml(REPO_ROOT / "config" / "block_cad_models.yaml")["block_cad_models"]
    model_name = cfg.get("default_model", "lego_like_20mm_block")
    return cfg["models"][model_name]


def pose_backend_intrinsics(intrinsics: dict) -> dict[str, float]:
    if all(key in intrinsics for key in ("fx", "fy", "ppx", "ppy")):
        return {
            "fx": float(intrinsics["fx"]),
            "fy": float(intrinsics["fy"]),
            "ppx": float(intrinsics["ppx"]),
            "ppy": float(intrinsics["ppy"]),
            "width": float(intrinsics.get("width", 0.0)),
            "height": float(intrinsics.get("height", 0.0)),
        }
    matrix = intrinsics["camera_matrix"]
    return {
        "fx": float(matrix[0][0]),
        "fy": float(matrix[1][1]),
        "ppx": float(matrix[0][2]),
        "ppy": float(matrix[1][2]),
        "width": float(intrinsics.get("width", 0.0)),
        "height": float(intrinsics.get("height", 0.0)),
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Prepare RGB-D/mask/mesh input package for CAD-based 6D pose backends.")
    parser.add_argument("--block", default="red_block")
    parser.add_argument("--serial", default="035622061159")
    parser.add_argument("--num-frames", type=int, default=10)
    parser.add_argument("--width", type=int, default=None)
    parser.add_argument("--height", type=int, default=None)
    parser.add_argument("--fps", type=int, default=None)
    parser.add_argument(
        "--intrinsics-config",
        type=Path,
        default=REPO_ROOT / "config" / "calibration" / "chest_d415_eye_to_hand.yaml",
        help="Calibration YAML that provides camera_intrinsics for the selected RealSense.",
    )
    parser.add_argument("--output-dir", type=Path, default=Path("/tmp/openarm_cad_pose_input"))
    parser.add_argument("--mask-margin-ratio", type=float, default=0.08)
    parser.add_argument("--preview", action="store_true", help="Show live image/mask preview and save only when s is pressed.")
    parser.add_argument(
        "--manual-roi",
        action="store_true",
        help="In preview mode, press r to draw a manual ROI mask. Saving then does not require YOLO detection.",
    )
    parser.add_argument(
        "--live-state-file",
        type=Path,
        default=None,
        help="Optional gravity-comp live-state YAML to snapshot into the package at save time.",
    )
    parser.add_argument("--window-name", default="CAD Pose Input Capture")
    return parser.parse_args()


def save_package(
    *,
    args: argparse.Namespace,
    color: np.ndarray,
    depth: np.ndarray,
    detection: dict,
    mask: np.ndarray | None,
    depth_scale: float,
    intrinsics: dict,
    cad_cfg: dict,
) -> Path:
    out_dir = args.output_dir / now_stamp()
    out_dir.mkdir(parents=True, exist_ok=True)
    rgb_path = out_dir / "rgb.png"
    depth_path = out_dir / "depth.npy"
    depth_png_path = out_dir / "depth_uint16.png"
    mask_path = out_dir / "mask.png"
    detection_path = out_dir / "detection.json"
    package_path = out_dir / "package.json"
    live_state_snapshot_path = None

    if mask is None:
        mask = make_bbox_mask(color.shape[:2], detection["bbox"], args.mask_margin_ratio)
    cv2.imwrite(str(rgb_path), color)
    np.save(depth_path, depth)
    cv2.imwrite(str(depth_png_path), depth)
    cv2.imwrite(str(mask_path), mask)
    detection_path.write_text(json.dumps(detection, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if args.live_state_file is not None and args.live_state_file.exists():
        live_state_snapshot_path = out_dir / args.live_state_file.name
        shutil.copy2(args.live_state_file, live_state_snapshot_path)

    package = RGBDMaskPoseInput(
        block=args.block,
        frame_id="camera_color_optical_frame",
        rgb_path=rgb_path,
        depth_path=depth_path,
        mask_path=mask_path,
        intrinsics=pose_backend_intrinsics(intrinsics),
        mesh_path=REPO_ROOT / cad_cfg["mesh_obj"],
        metadata_path=REPO_ROOT / cad_cfg["metadata_json"],
        depth_scale=float(depth_scale),
    )
    package.write_json(package_path)
    if live_state_snapshot_path is not None:
        payload = json.loads(package_path.read_text(encoding="utf-8"))
        payload["live_state_snapshot_path"] = str(live_state_snapshot_path)
        package_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"package_json": str(package_path), **package.to_dict()}, ensure_ascii=False, indent=2))
    return package_path


def main() -> int:
    args = parse_args()
    pose_cfg = load_yaml(REPO_ROOT / "config" / "block_pose6d.yaml")["block_pose6d"]
    camera_cfg = pose_cfg.get("camera", {})
    eye_cfg = load_yaml(args.intrinsics_config)
    intrinsics = eye_cfg["camera_intrinsics"]
    cad_cfg = load_cad_model_config()

    detector = build_detector()
    capture = RGBDCapture(
        int(args.width or camera_cfg.get("width", 640)),
        int(args.height or camera_cfg.get("height", 480)),
        int(args.fps or camera_cfg.get("fps", 30)),
        serial=args.serial,
    )
    best_detection = None
    best_color = None
    best_depth = None
    best_mask = None
    capture.start()
    try:
        if args.preview:
            cv2.namedWindow(args.window_name, cv2.WINDOW_NORMAL)
            manual_detection = None
            manual_mask = None
            while True:
                color, depth = capture.read()
                detection = detector.detect_blocks([args.block], image=color)[args.block]
                yolo_mask = (
                    make_bbox_mask(color.shape[:2], detection["bbox"], args.mask_margin_ratio)
                    if detection.get("visible", False)
                    else None
                )
                preview_detection = manual_detection or detection
                preview_mask = manual_mask if manual_mask is not None else yolo_mask
                cv2.imshow(
                    args.window_name,
                    draw_preview(
                        color,
                        preview_detection,
                        preview_mask,
                        args.block,
                        manual_roi_enabled=args.manual_roi,
                    ),
                )
                key = cv2.waitKey(1) & 0xFF
                if key == ord("r") and args.manual_roi:
                    roi = cv2.selectROI(args.window_name, color, showCrosshair=True, fromCenter=False)
                    x, y, w, h = [int(round(v)) for v in roi]
                    if w <= 0 or h <= 0:
                        print("manual ROI cancelled")
                        continue
                    manual_mask = np.zeros(color.shape[:2], dtype=np.uint8)
                    manual_mask[y : y + h, x : x + w] = 255
                    manual_detection = {
                        "visible": True,
                        "bbox": [float(x), float(y), float(w), float(h)],
                        "confidence": 1.0,
                        "source": "manual_roi",
                    }
                    print(f"manual ROI set: x={x} y={y} w={w} h={h}; press s to save")
                    continue
                if key == ord("s"):
                    selected_detection = manual_detection if manual_detection is not None else detection
                    selected_mask = manual_mask if manual_mask is not None else yolo_mask
                    if not selected_detection.get("visible", False) or selected_mask is None:
                        print(f"{args.block} not detected and no manual ROI; press r to draw ROI or adjust view")
                        continue
                    best_detection = selected_detection
                    best_color = color.copy()
                    best_depth = depth.copy()
                    best_mask = selected_mask.copy()
                    break
                if key in (ord("q"), 27):
                    cv2.destroyWindow(args.window_name)
                    return 1
            cv2.destroyWindow(args.window_name)
        else:
            for _ in range(max(1, args.num_frames)):
                color, depth = capture.read()
                detection = detector.detect_blocks([args.block], image=color)[args.block]
                if detection.get("visible", False) and (
                    best_detection is None
                    or float(detection.get("confidence", 0.0)) > float(best_detection.get("confidence", 0.0))
                ):
                    best_detection = detection
                    best_color = color.copy()
                    best_depth = depth.copy()
                    best_mask = make_bbox_mask(color.shape[:2], detection["bbox"], args.mask_margin_ratio)
    finally:
        depth_scale = capture.depth_scale
        capture.stop()

    if best_detection is None or best_color is None or best_depth is None:
        raise RuntimeError(f"{args.block} not detected")

    save_package(
        args=args,
        color=best_color,
        depth=best_depth,
        detection=best_detection,
        mask=best_mask,
        depth_scale=depth_scale,
        intrinsics=intrinsics,
        cad_cfg=cad_cfg,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
