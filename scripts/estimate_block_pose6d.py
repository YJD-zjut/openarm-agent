#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import cv2
import numpy as np
import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_ROOT = REPO_ROOT / "src"
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from perception.block_pose6d_estimator import estimate_block_pose_from_points, pose_result_to_dict  # noqa: E402
from scripts.estimate_block_pointcloud import (  # noqa: E402
    RGBDCapture,
    build_detector,
    load_yaml,
    matrix_from_payload,
    resolve_eye_to_hand_config,
    sample_bbox_points,
    transform_points,
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Estimate block 6D pose from YOLO bbox + aligned RealSense depth + known cuboid/connector geometry."
    )
    parser.add_argument("--block", default="red_block")
    parser.add_argument("--num-frames", type=int, default=10)
    parser.add_argument("--width", type=int, default=None)
    parser.add_argument("--height", type=int, default=None)
    parser.add_argument("--fps", type=int, default=None)
    parser.add_argument("--serial", default=None, help="Optional RealSense serial number, e.g. D415 035622061159.")
    parser.add_argument(
        "--output-frame",
        choices=["base", "camera"],
        default="base",
        help="Use base for a calibrated eye-to-hand camera. Use camera for an uncalibrated local RealSense.",
    )
    parser.add_argument(
        "--depth-cluster-window-m",
        type=float,
        default=0.08,
        help="Depth window around the median bbox depth in camera-frame mode.",
    )
    parser.add_argument("--config", type=Path, default=REPO_ROOT / "config" / "block_pose6d.yaml")
    parser.add_argument("--output", type=Path, default=None)
    parser.add_argument("--debug-image", type=Path, default=None)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    pose_cfg = load_yaml(args.config)["block_pose6d"]
    assembly_cfg = load_yaml(REPO_ROOT / "config" / "air_bimanual_assembly.yaml")["air_bimanual_assembly"]
    object_cfg = assembly_cfg["objects"][args.block]
    nominal_size = float(object_cfg.get("nominal_size_xyz_m", [0.02, 0.02, 0.02])[0])

    camera_cfg = pose_cfg.get("camera", {})
    point_cfg = pose_cfg.get("pointcloud", {})
    output = args.output or Path(pose_cfg.get("outputs", {}).get("default_json", "/tmp/openarm_block_pose6d.json"))
    debug_image = args.debug_image or Path(
        pose_cfg.get("outputs", {}).get("default_debug_image", "/tmp/openarm_block_pose6d_debug.png")
    )

    calibration_cfg = load_yaml(REPO_ROOT / "config" / "calibration.yaml")
    eye_cfg = resolve_eye_to_hand_config(calibration_cfg)
    intrinsics = eye_cfg["camera_intrinsics"]
    T_base_camera = None
    normal = np.asarray([0.0, 0.0, 1.0], dtype=np.float64)
    offset_d = 0.0
    frame_id = "camera_color_optical_frame"
    if args.output_frame == "base":
        T_base_camera = matrix_from_payload(eye_cfg["calibration"]["T_base_camera"])
        plane = calibration_cfg["eye_to_hand"]["workspace_plane"]
        normal = np.asarray(plane.get("normal", [0.0, 0.0, 1.0]), dtype=np.float64)
        normal = normal / max(1e-9, float(np.linalg.norm(normal)))
        offset_d = float(plane.get("offset_d", 0.0))
        frame_id = pose_cfg.get("frame_id", "openarm_body_link0")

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
    capture.start()
    try:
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
    finally:
        capture.stop()

    if best_detection is None or best_color is None or best_depth is None:
        raise RuntimeError(f"{args.block} not detected")

    points_camera, uv = sample_bbox_points(
        best_detection["bbox"],
        best_depth,
        intrinsics,
        capture.depth_scale,
        int(point_cfg.get("stride", 2)),
        float(point_cfg.get("bbox_margin_ratio", 0.12)),
    )
    if args.output_frame == "base":
        points_all = transform_points(T_base_camera, points_camera)
        height = points_all @ normal + offset_d
        mask = (height >= float(point_cfg.get("min_height_above_plane_m", 0.004))) & (
            height <= float(point_cfg.get("max_height_above_plane_m", 0.070))
        )
    else:
        points_all = points_camera
        depths = points_all[:, 2]
        median_depth = float(np.median(depths))
        half_window = float(args.depth_cluster_window_m) * 0.5
        mask = np.abs(depths - median_depth) <= half_window
        # Camera-frame mode is for local, uncalibrated experiments. The connector normal is coarse
        # until D415 extrinsics or connector keypoints are available.
        normal = np.asarray([0.0, 0.0, -1.0], dtype=np.float64)
        offset_d = median_depth
    points_base = points_all[mask]
    object_uv = uv[mask]
    min_points = int(point_cfg.get("min_object_points", 40))
    if points_base.shape[0] < min_points:
        raise RuntimeError(f"Too few object points for pose6d: {points_base.shape[0]} < {min_points}")

    result = estimate_block_pose_from_points(
        block=args.block,
        points_base=points_base,
        plane_normal=normal,
        plane_offset_d=offset_d,
        nominal_size_m=nominal_size,
        connector_cfg=object_cfg.get("connector"),
    )
    payload = pose_result_to_dict(result)
    payload.update(
        {
            "method": pose_cfg.get("method", "yolo_depth_cuboid_fit"),
            "frame_id": frame_id,
            "output_frame": args.output_frame,
            "detection": best_detection,
            "num_depth_points": int(points_camera.shape[0]),
            "num_object_points": int(points_base.shape[0]),
        }
    )
    output.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    debug = best_color.copy()
    x, y, w, h = best_detection["bbox"]
    cv2.rectangle(debug, (int(x), int(y)), (int(x + w), int(y + h)), (40, 220, 40), 2)
    for u, v in object_uv[:: max(1, len(object_uv) // 300)]:
        cv2.circle(debug, (int(u), int(v)), 1, (0, 0, 255), -1)
    center = payload["center_base_xyz"]
    axis = payload.get("connector", {}).get("axis_base", [0.0, 0.0, 0.0])
    cv2.putText(
        debug,
        f"{args.block} pose6d center=({center[0]:.3f},{center[1]:.3f},{center[2]:.3f})",
        (12, 28),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.55,
        (40, 220, 40),
        2,
    )
    cv2.putText(
        debug,
        f"connector_axis=({axis[0]:.2f},{axis[1]:.2f},{axis[2]:.2f}) points={points_base.shape[0]}",
        (12, 54),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.55,
        (40, 220, 40),
        2,
    )
    cv2.imwrite(str(debug_image), debug)

    print(json.dumps(payload, ensure_ascii=False))
    print(f"saved: {output}")
    print(f"debug_image: {debug_image}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
