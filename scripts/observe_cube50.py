#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import sys
import warnings
from pathlib import Path

import cv2
import numpy as np
import torch
import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "src"))
sys.path.insert(0, str(REPO_ROOT))

from perception.block_pose6d_estimator import pose_result_to_dict, rotation_matrix_to_quaternion_xyzw
from perception.cube50_pose import (estimate_tabletop_cube50, estimate_top_square_orientation,
                                    upward_table_plane)
from perception.yolo_detector import YOLODetector
from scripts.estimate_block_pointcloud import (RGBDCapture, active_eye_to_hand_calibration_path,
                                               sample_bbox_points, transform_points)


def load_yaml(path: Path) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}


def load_diagnostic_plane(path: Path) -> tuple[np.ndarray, float]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    frames = payload.get("frames", [])
    if len(frames) < 3:
        raise ValueError("table diagnostic has insufficient stable plane fits")
    qualified = [frame for frame in frames
                 if frame["inlier_fraction"] >= .8 and frame["rms_m"] <= .005]
    if len(qualified) < max(3, int(np.ceil(.6 * len(frames)))):
        raise ValueError("table diagnostic has insufficient stable plane fits")
    normals = np.asarray([frame["normal"] for frame in qualified], dtype=float)
    offsets = np.asarray([frame["offset_d"] for frame in qualified], dtype=float)
    normal = np.median(normals, axis=0)
    normal /= np.linalg.norm(normal)
    if np.max(np.linalg.norm(normals - normal, axis=1)) > np.deg2rad(1.) or np.std(offsets) > .003:
        raise ValueError("table diagnostic plane is unstable across frames")
    return normal, float(np.median(offsets))


def main() -> int:
    parser = argparse.ArgumentParser(description="Observe 50 mm red cubes with chest D415; no robot commands")
    parser.add_argument("--frames", type=int, default=12)
    parser.add_argument("--output", type=Path, default=REPO_ROOT / "logs" / "cube50_observation.json")
    parser.add_argument("--debug-image", type=Path, default=REPO_ROOT / "logs" / "cube50_observation.png")
    parser.add_argument("--debug-points", type=Path, help="Save detected cube depth points for geometric diagnostics")
    parser.add_argument("--calibration", type=Path, default=active_eye_to_hand_calibration_path(),
                        help="Chest camera extrinsic YAML (defaults to config/calibration.yaml)")
    parser.add_argument("--table-diagnostic", type=Path,
                        help="Use a read-only provisional tabletop plane from diagnose_cube50_table.py")
    args = parser.parse_args()
    if args.frames < 1:
        parser.error("--frames must be positive")

    cfg = load_yaml(REPO_ROOT / "config" / "cube50_perception.yaml")["cube50_perception"]
    weights = REPO_ROOT / cfg["weights"]
    if not weights.is_file():
        raise FileNotFoundError(weights)
    calibration = load_yaml(args.calibration)
    calibration_quality = calibration.get("quality", {})
    calibrated_base = (
        args.calibration.resolve() == active_eye_to_hand_calibration_path().resolve()
        and int(calibration_quality.get("num_samples_used", 0)) >= 20
        and float(calibration_quality.get("validation_error_m", float("inf"))) <= .015
        and float(calibration_quality.get("max_translation_error_m", float("inf"))) <= .03
        and not args.table_diagnostic
    )
    table = load_yaml(REPO_ROOT / "config" / "calibration.yaml")["eye_to_hand"]["workspace_plane"]
    detector = YOLODetector(
        {"objects": {cfg["class_name"]: {"size_m": 0.05}}},
        {"repo_root": str(REPO_ROOT), "yolo": {
            "weights": cfg["weights"], "confidence_threshold": cfg["confidence_threshold"],
            "image_size": 640, "device": "cuda" if torch.cuda.is_available() else "cpu",
            "allow_mock_if_missing": False,
        }},
    )
    camera = RGBDCapture(640, 480, 30, serial=cfg["camera_serial"])
    camera.start()
    try:
        depths = []
        for _ in range(args.frames):
            color, depth = camera.read()
            depths.append(depth.copy())
    finally:
        camera.stop()

    depth_stack = np.asarray(depths, dtype=np.float32)
    depth_stack[depth_stack == 0] = np.nan
    with warnings.catch_warnings():
        warnings.filterwarnings("ignore", message="All-NaN slice encountered", category=RuntimeWarning)
        depth = np.nanmedian(depth_stack, axis=0)
    depth = np.nan_to_num(depth, nan=0.).astype(np.uint16)

    detections = detector.detect_instances([cfg["class_name"]], color)[cfg["class_name"]]
    intrinsic = calibration["camera_intrinsics"]
    T_base_camera = np.asarray(calibration["calibration"]["T_base_camera"]["matrix"], dtype=float)
    if args.table_diagnostic:
        normal, offset = load_diagnostic_plane(args.table_diagnostic)
        table_status = "provisional_unverified_base_frame"
    else:
        normal = np.asarray(table["normal"], dtype=float)
        offset = float(table["offset_d"])
        table_status = "active_measured_plane"
    upward_normal, upward_offset = upward_table_plane(normal, offset)
    observations = []
    point_sets = []
    debug = color.copy()
    for detection in detections:
        points_camera, _ = sample_bbox_points(
            detection["bbox"], depth, intrinsic, camera.depth_scale,
            int(cfg["depth_stride_pixels"]), float(cfg["bbox_margin_ratio"]),
        )
        points_base = transform_points(T_base_camera, points_camera)
        point_sets.append(points_base)
        heights = points_base @ upward_normal + upward_offset
        bx, by, bw, bh = detection["bbox"]
        ring_camera, ring_uv = sample_bbox_points(
            [bx - bw * .5, by - bh * .5, bw * 2., bh * 2.],
            depth, intrinsic, camera.depth_scale,
            int(cfg["depth_stride_pixels"]), 0.0,
        )
        outside_cube = ((ring_uv[:, 0] < bx - 5) | (ring_uv[:, 0] > bx + bw + 5) |
                        (ring_uv[:, 1] < by - 5) | (ring_uv[:, 1] > by + bh + 5))
        ring_base = transform_points(T_base_camera, ring_camera[outside_cube])
        ring_heights = ring_base @ upward_normal + upward_offset
        height_range = (float(cfg["min_height_above_table_m"]),
                        float(cfg["max_height_above_table_m"]))
        item = {
            "detection": detection,
            "center_valid": False,
            "base_frame_verified": calibrated_base,
            "depth_diagnostics": {
                "sampled_points": int(len(points_base)),
                "candidate_cube_points": int(np.count_nonzero(
                    (heights >= height_range[0]) & (heights <= height_range[1]))),
                "height_p05_p50_p95_m": np.percentile(heights, [5, 50, 95]).tolist()
                if len(heights) else None,
                "surrounding_table_points": int(len(ring_heights)),
                "surrounding_table_height_p05_p50_p95_m":
                    np.percentile(ring_heights, [5, 50, 95]).tolist()
                    if len(ring_heights) else None,
            },
        }
        try:
            result = estimate_tabletop_cube50(
                points_base, normal, offset,
                min_points=int(cfg["min_points"]),
                min_height_m=float(cfg["min_height_above_table_m"]),
                max_height_m=float(cfg["max_height_above_table_m"]),
            )
            item.update(pose_result_to_dict(result))
            item["center_valid"] = True
            try:
                rotation, uncertainty, yaw_quality = estimate_top_square_orientation(
                    points_base, normal, offset)
                transform = np.asarray(item["T_base_block"])
                transform[:3, :3] = rotation
                item["T_base_block"] = transform.tolist()
                item["rotation_base_block"] = rotation.tolist()
                item["quaternion_base_block_xyzw"] = rotation_matrix_to_quaternion_xyzw(rotation)
                item["quality"]["top_square"] = yaw_quality
                item["grasp_orientation_uncertainty_deg"] = uncertainty
                item["grasp_orientation_status"] = (
                    "top_square_edges" if uncertainty <= 8.0 else "top_square_edges_uncertain")
            except ValueError as exc:
                item["grasp_orientation_uncertainty_deg"] = 45.0
                item["grasp_orientation_status"] = "top_square_edges_unavailable"
                item["grasp_orientation_reason"] = str(exc)
        except ValueError as exc:
            item["reason"] = str(exc)
        observations.append(item)
        x, y, w, h = [int(round(v)) for v in detection["bbox"]]
        cv2.rectangle(debug, (x, y), (x + w, y + h), (0, 180, 0) if item["center_valid"] else (0, 0, 220), 2)
        label = ("provisional center" if item["center_valid"] and not item["base_frame_verified"]
                 else "center" if item["center_valid"] else "invalid pose")
        cv2.putText(debug, f"cube {detection['confidence']:.2f} {label}",
                    (x, max(20, y - 7)), cv2.FONT_HERSHEY_SIMPLEX, .55, (0, 180, 0), 2)

    output = {"frame_id": "openarm_body_link0", "camera": "chest_d415",
              "calibration_file": str(args.calibration),
              "table_plane_status": table_status,
              "base_frame_verified": calibrated_base,
              "calibration_validation_error_m": calibration_quality.get("validation_error_m"),
              "inference_device": detector.device,
              "model": str(weights), "block_size_m": 0.05, "observations": observations}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.debug_image.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(output, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    cv2.imwrite(str(args.debug_image), debug)
    if args.debug_points:
        args.debug_points.parent.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(args.debug_points, **{f"cube_{i}": points for i, points in enumerate(point_sets)})
    print(json.dumps({"inference_device": detector.device, "detections": len(detections),
                      "valid_centers": sum(x["center_valid"] for x in observations),
                      "output": str(args.output), "debug_image": str(args.debug_image)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
