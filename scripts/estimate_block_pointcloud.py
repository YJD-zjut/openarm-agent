#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path


def sanitize_pythonpath() -> None:
    current = os.environ.get("PYTHONPATH", "")
    if current:
        filtered = [entry for entry in current.split(":") if entry and ".pydeps" not in entry]
        os.environ["PYTHONPATH"] = ":".join(filtered)
    sys.path[:] = [entry for entry in sys.path if ".pydeps" not in entry]


sanitize_pythonpath()

import cv2
import numpy as np
import pyrealsense2 as rs
import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_ROOT = REPO_ROOT / "src"
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))

from logger import setup_logger
from perception.planar_calibration import PlanarCalibration
from perception.yolo_detector import YOLODetector


def load_yaml(path: Path) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}


def matrix_from_payload(payload: dict) -> np.ndarray:
    matrix = payload.get("matrix")
    if matrix is None:
        raise KeyError("Expected transform payload with matrix field")
    return np.asarray(matrix, dtype=np.float64)


def active_eye_to_hand_calibration_path(calibration_cfg: dict | None = None) -> Path:
    config = calibration_cfg if calibration_cfg is not None else load_yaml(REPO_ROOT / "config" / "calibration.yaml")
    calibration_file = config.get("eye_to_hand", {}).get("calibration_file")
    if not calibration_file:
        raise ValueError("config/calibration.yaml must specify eye_to_hand.calibration_file")
    path = Path(calibration_file)
    return path if path.is_absolute() else REPO_ROOT / path


def resolve_eye_to_hand_config(calibration_cfg: dict) -> dict:
    return load_yaml(active_eye_to_hand_calibration_path(calibration_cfg))


def transform_points(transform: np.ndarray, points_xyz: np.ndarray) -> np.ndarray:
    points_h = np.ones((points_xyz.shape[0], 4), dtype=np.float64)
    points_h[:, :3] = points_xyz
    return (transform @ points_h.T).T[:, :3]


class RGBDCapture:
    def __init__(self, width: int, height: int, fps: int, serial: str | None = None) -> None:
        self.pipeline = rs.pipeline()
        self.config = rs.config()
        if serial:
            self.config.enable_device(str(serial))
        self.config.enable_stream(rs.stream.color, width, height, rs.format.bgr8, fps)
        self.config.enable_stream(rs.stream.depth, width, height, rs.format.z16, fps)
        self.align = rs.align(rs.stream.color)
        self.profile = None
        self.depth_scale = 0.001
        self.started = False

    def start(self) -> None:
        self.profile = self.pipeline.start(self.config)
        depth_sensor = self.profile.get_device().first_depth_sensor()
        self.depth_scale = float(depth_sensor.get_depth_scale())
        self.started = True

    def read(self) -> tuple[np.ndarray, np.ndarray]:
        frames = self.pipeline.wait_for_frames()
        aligned = self.align.process(frames)
        color_frame = aligned.get_color_frame()
        depth_frame = aligned.get_depth_frame()
        if not color_frame or not depth_frame:
            raise RuntimeError("Failed to read aligned color/depth frame")
        color = np.asanyarray(color_frame.get_data())
        depth = np.asanyarray(depth_frame.get_data())
        return color, depth

    def stop(self) -> None:
        if self.started:
            self.pipeline.stop()
            self.started = False


def build_detector():
    assembly_cfg = load_yaml(REPO_ROOT / "config" / "assembly_objects.yaml")
    perception_cfg = load_yaml(REPO_ROOT / "config" / "perception_config.yaml")
    detector_cfg = dict(perception_cfg["perception"])
    detector_cfg["repo_root"] = str(REPO_ROOT)
    calibration = PlanarCalibration(REPO_ROOT / detector_cfg["calibration"]["calibration_file"])
    return YOLODetector(assembly_cfg, detector_cfg, calibration)


def sample_bbox_points(
    bbox: list[float],
    depth: np.ndarray,
    intrinsics: dict,
    depth_scale: float,
    stride: int,
    margin_ratio: float,
) -> tuple[np.ndarray, np.ndarray]:
    x, y, w, h = bbox
    x1 = int(max(0, round(x + w * margin_ratio)))
    y1 = int(max(0, round(y + h * margin_ratio)))
    x2 = int(min(depth.shape[1] - 1, round(x + w * (1.0 - margin_ratio))))
    y2 = int(min(depth.shape[0] - 1, round(y + h * (1.0 - margin_ratio))))
    us, vs = np.meshgrid(np.arange(x1, x2 + 1, stride), np.arange(y1, y2 + 1, stride))
    uv = np.column_stack([us.reshape(-1), vs.reshape(-1)])
    z = depth[uv[:, 1], uv[:, 0]].astype(np.float64) * float(depth_scale)
    valid = np.isfinite(z) & (z > 0.05) & (z < 2.0)
    uv = uv[valid]
    z = z[valid]
    if uv.size == 0:
        return np.empty((0, 3), dtype=np.float64), np.empty((0, 2), dtype=np.int32)
    fx = float(intrinsics["fx"])
    fy = float(intrinsics["fy"])
    ppx = float(intrinsics["ppx"])
    ppy = float(intrinsics["ppy"])
    x_cam = (uv[:, 0].astype(np.float64) - ppx) * z / fx
    y_cam = (uv[:, 1].astype(np.float64) - ppy) * z / fy
    points_camera = np.column_stack([x_cam, y_cam, z])
    return points_camera, uv.astype(np.int32)


def robust_center(points: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    if points.shape[0] == 0:
        raise ValueError("No points available")
    median = np.median(points, axis=0)
    mad = np.median(np.abs(points - median), axis=0)
    scale = np.maximum(mad * 3.0, np.asarray([0.015, 0.015, 0.015]))
    keep = np.all(np.abs(points - median) <= scale, axis=1)
    filtered = points[keep]
    if filtered.shape[0] < max(10, points.shape[0] // 5):
        filtered = points
    return np.median(filtered, axis=0), filtered


def estimate_once(
    detector,
    capture: RGBDCapture,
    block: str,
    num_frames: int,
    intrinsics: dict,
    T_base_camera: np.ndarray,
    normal: np.ndarray,
    offset_d: float,
    stride: int,
    bbox_margin_ratio: float,
    min_height_above_plane: float,
    max_height_above_plane: float,
) -> tuple[dict, np.ndarray, np.ndarray]:
    best_detection = None
    best_color = None
    best_depth = None
    for _ in range(max(1, num_frames)):
        color, depth = capture.read()
        detection = detector.detect_blocks([block], image=color)[block]
        if detection.get("visible", False) and (
            best_detection is None
            or float(detection.get("confidence", 0.0)) > float(best_detection.get("confidence", 0.0))
        ):
            best_detection = detection
            best_color = color.copy()
            best_depth = depth.copy()
    if best_detection is None or best_color is None or best_depth is None:
        raise RuntimeError(f"{block} not detected")

    points_camera, uv = sample_bbox_points(
        best_detection["bbox"],
        best_depth,
        intrinsics,
        capture.depth_scale,
        max(1, stride),
        float(bbox_margin_ratio),
    )
    if points_camera.shape[0] == 0:
        raise RuntimeError("No valid depth points in bbox")

    points_base = transform_points(T_base_camera, points_camera)
    signed_height = points_base @ normal + offset_d
    object_mask = (signed_height >= min_height_above_plane) & (
        signed_height <= max_height_above_plane
    )
    object_points = points_base[object_mask]
    object_uv = uv[object_mask]
    if object_points.shape[0] < 10:
        raise RuntimeError(
            f"Too few object points above plane: {object_points.shape[0]} / {points_base.shape[0]}"
        )

    center_base, filtered_points = robust_center(object_points)
    height_values = object_points @ normal + offset_d
    min_xyz = np.percentile(filtered_points, 5, axis=0)
    max_xyz = np.percentile(filtered_points, 95, axis=0)
    payload = {
        "block": block,
        "detection": best_detection,
        "depth_scale": capture.depth_scale,
        "num_depth_points": int(points_base.shape[0]),
        "num_object_points": int(object_points.shape[0]),
        "num_filtered_points": int(filtered_points.shape[0]),
        "center_base_xyz": [float(v) for v in center_base],
        "extent_base_xyz_p05_p95": {
            "min": [float(v) for v in min_xyz],
            "max": [float(v) for v in max_xyz],
            "size": [float(v) for v in (max_xyz - min_xyz)],
        },
        "height_above_plane_m": {
            "median": float(np.median(height_values)),
            "p05": float(np.percentile(height_values, 5)),
            "p95": float(np.percentile(height_values, 95)),
        },
        "plane": {
            "normal": [float(v) for v in normal],
            "offset_d": offset_d,
        },
    }
    return payload, best_color, object_uv


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Estimate block 3D center from YOLO bbox + aligned RealSense depth.")
    parser.add_argument("--block", default="red_block")
    parser.add_argument("--num-frames", type=int, default=10)
    parser.add_argument("--samples", type=int, default=1)
    parser.add_argument("--sample-period", type=float, default=0.25)
    parser.add_argument("--width", type=int, default=640)
    parser.add_argument("--height", type=int, default=480)
    parser.add_argument("--fps", type=int, default=30)
    parser.add_argument("--serial", default=None, help="Optional RealSense serial number.")
    parser.add_argument("--stride", type=int, default=2)
    parser.add_argument("--bbox-margin-ratio", type=float, default=0.18)
    parser.add_argument("--min-height-above-plane", type=float, default=0.006)
    parser.add_argument("--max-height-above-plane", type=float, default=0.080)
    parser.add_argument("--debug-image", type=Path, default=Path("/tmp/openarm_block_pointcloud_debug.png"))
    parser.add_argument("--output", type=Path, default=Path("/tmp/openarm_block_pointcloud.json"))
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    logger = setup_logger()
    calibration_cfg = load_yaml(REPO_ROOT / "config" / "calibration.yaml")
    eye_cfg = resolve_eye_to_hand_config(calibration_cfg)
    T_base_camera = matrix_from_payload(eye_cfg["calibration"]["T_base_camera"])
    intrinsics = eye_cfg["camera_intrinsics"]
    plane = calibration_cfg["eye_to_hand"]["workspace_plane"]
    normal = np.asarray(plane.get("normal", [0.0, 0.0, 1.0]), dtype=np.float64)
    normal = normal / max(1e-9, float(np.linalg.norm(normal)))
    offset_d = float(plane.get("offset_d", 0.0))

    detector = build_detector()
    capture = RGBDCapture(args.width, args.height, args.fps, serial=args.serial)
    payloads: list[dict] = []
    last_color = None
    last_uv = None
    capture.start()
    try:
        for idx in range(max(1, args.samples)):
            payload, color, object_uv = estimate_once(
                detector=detector,
                capture=capture,
                block=args.block,
                num_frames=args.num_frames,
                intrinsics=intrinsics,
                T_base_camera=T_base_camera,
                normal=normal,
                offset_d=offset_d,
                stride=max(1, args.stride),
                bbox_margin_ratio=float(args.bbox_margin_ratio),
                min_height_above_plane=float(args.min_height_above_plane),
                max_height_above_plane=float(args.max_height_above_plane),
            )
            payload["sample"] = idx + 1
            payloads.append(payload)
            last_color = color
            last_uv = object_uv
            logger.info(
                "Point-cloud sample %d: center=%s height=%.4f points=%d",
                idx + 1,
                [round(float(v), 4) for v in payload["center_base_xyz"]],
                float(payload["height_above_plane_m"]["median"]),
                int(payload["num_object_points"]),
            )
            time.sleep(max(0.0, args.sample_period))
    finally:
        capture.stop()

    if not payloads or last_color is None or last_uv is None:
        print("No pointcloud estimates. Abort.")
        return 1

    centers = np.asarray([p["center_base_xyz"] for p in payloads], dtype=np.float64)
    heights = np.asarray([p["height_above_plane_m"]["median"] for p in payloads], dtype=np.float64)
    summary = dict(payloads[-1])
    summary["samples"] = payloads
    summary["summary"] = {
        "num_samples": len(payloads),
        "center_median_xyz": [float(v) for v in np.median(centers, axis=0)],
        "center_mean_xyz": [float(v) for v in np.mean(centers, axis=0)],
        "center_std_xyz": [float(v) for v in np.std(centers, axis=0)],
        "center_range_xyz": {
            "min": [float(v) for v in np.min(centers, axis=0)],
            "max": [float(v) for v in np.max(centers, axis=0)],
        },
        "height_median_m": float(np.median(heights)),
        "height_std_m": float(np.std(heights)),
    }
    args.output.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

    debug = last_color.copy()
    x, y, w, h = payloads[-1]["detection"]["bbox"]
    cv2.rectangle(
        debug,
        (int(round(x)), int(round(y))),
        (int(round(x + w)), int(round(y + h))),
        (40, 220, 40),
        2,
    )
    for u, v in last_uv[:: max(1, len(last_uv) // 250)]:
        cv2.circle(debug, (int(u), int(v)), 1, (0, 0, 255), -1)
    center_base = np.asarray(summary["summary"]["center_median_xyz"], dtype=np.float64)
    text = (
        f"center=({center_base[0]:.3f},{center_base[1]:.3f},{center_base[2]:.3f}) "
        f"h={summary['summary']['height_median_m']:.3f} samples={len(payloads)}"
    )
    cv2.putText(debug, text, (12, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (40, 220, 40), 2)
    cv2.imwrite(str(args.debug_image), debug)

    logger.info("Point-cloud grasp target: %s", json.dumps(summary, ensure_ascii=False))
    print("pointcloud target:", json.dumps(summary, ensure_ascii=False))
    print(f"saved: {args.output}")
    print(f"debug_image: {args.debug_image}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
