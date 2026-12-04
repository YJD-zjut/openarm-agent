#!/usr/bin/env python3
from __future__ import annotations

import argparse
from datetime import datetime
import json
import sys
from pathlib import Path

import cv2
import numpy as np
import open3d as o3d

REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_ROOT = REPO_ROOT / "src"
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from perception.block_pose6d_estimator import estimate_block_pose_from_points, pose_result_to_dict  # noqa: E402
from perception.block_connectors import connector_candidates_from_block_pose  # noqa: E402
from perception.cad_pose_backend import CadPoseResult  # noqa: E402
from scripts.estimate_block_pointcloud import (  # noqa: E402
    RGBDCapture,
    build_detector,
    load_yaml,
    sample_bbox_points,
)


def now_stamp() -> str:
    return datetime.now().strftime("%Y%m%d_%H%M%S_%f")


def make_pcd(points: np.ndarray) -> o3d.geometry.PointCloud:
    pcd = o3d.geometry.PointCloud()
    pcd.points = o3d.utility.Vector3dVector(np.asarray(points, dtype=np.float64))
    return pcd


def preprocess(pcd: o3d.geometry.PointCloud, voxel_size: float) -> o3d.geometry.PointCloud:
    down = pcd.voxel_down_sample(float(voxel_size))
    if len(down.points) >= 3:
        down.estimate_normals(
            o3d.geometry.KDTreeSearchParamHybrid(radius=max(0.003, voxel_size * 4.0), max_nn=30)
        )
    return down


def load_cad_model(path: Path, voxel_size: float) -> o3d.geometry.PointCloud:
    pcd = o3d.io.read_point_cloud(str(path))
    if len(pcd.points) == 0:
        raise RuntimeError(f"CAD point cloud is empty: {path}")
    return preprocess(pcd, voxel_size)


def capture_observed_points(args: argparse.Namespace) -> tuple[np.ndarray, dict, np.ndarray, np.ndarray, float]:
    pose_cfg = load_yaml(REPO_ROOT / "config" / "block_pose6d.yaml")["block_pose6d"]
    camera_cfg = pose_cfg.get("camera", {})
    point_cfg = pose_cfg.get("pointcloud", {})
    eye_cfg = load_yaml(REPO_ROOT / "config" / "eye_to_hand_calibration.yaml")
    intrinsics = eye_cfg["camera_intrinsics"]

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
        depth_scale = capture.depth_scale
        capture.stop()

    if best_detection is None or best_color is None or best_depth is None:
        raise RuntimeError(f"{args.block} not detected")

    points_camera, uv = sample_bbox_points(
        best_detection["bbox"],
        best_depth,
        intrinsics,
        depth_scale,
        int(point_cfg.get("stride", 2)),
        float(point_cfg.get("bbox_margin_ratio", 0.08)),
    )
    if points_camera.shape[0] < 40:
        raise RuntimeError(f"Too few bbox depth points: {points_camera.shape[0]}")
    depths = points_camera[:, 2]
    median_depth = float(np.median(depths))
    half_window = float(args.depth_cluster_window_m) * 0.5
    mask = np.abs(depths - median_depth) <= half_window
    observed = points_camera[mask]
    object_uv = uv[mask]
    if observed.shape[0] < int(args.min_points):
        raise RuntimeError(f"Too few observed object points: {observed.shape[0]} < {args.min_points}")
    return observed, best_detection, best_color, object_uv, depth_scale


def run_icp(
    cad_pcd: o3d.geometry.PointCloud,
    observed_pcd: o3d.geometry.PointCloud,
    init_transform: np.ndarray,
    threshold: float,
) -> o3d.pipelines.registration.RegistrationResult:
    return o3d.pipelines.registration.registration_icp(
        cad_pcd,
        observed_pcd,
        float(threshold),
        init_transform,
        o3d.pipelines.registration.TransformationEstimationPointToPoint(),
        o3d.pipelines.registration.ICPConvergenceCriteria(max_iteration=80),
    )


def connector_poses_from_cad(transform: np.ndarray) -> dict:
    candidates = connector_candidates_from_block_pose(transform)
    peg = candidates["peg"]
    return {
        "peg_top": {
            "type": "peg",
            "center_camera_xyz": peg["center_xyz"],
            "tip_camera_xyz": peg["tip_xyz"],
            "axis_camera": peg["axis_xyz"],
            "diameter_m": peg["diameter_m"],
            "height_m": peg["height_m"],
        },
        "holes": {
            face: {
                "type": "hole",
                "face": face,
                "mouth_center_camera_xyz": hole["center_xyz"],
                "axis_camera": hole["axis_xyz"],
                "diameter_m": hole["diameter_m"],
                "approximate_depth_m": hole["approximate_depth_m"],
            }
            for face, hole in candidates["holes"].items()
        },
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="CAD point-cloud ICP pose baseline for the 20mm connector block.")
    parser.add_argument("--block", default="red_block")
    parser.add_argument("--serial", default="035622061159")
    parser.add_argument("--num-frames", type=int, default=15)
    parser.add_argument("--width", type=int, default=None)
    parser.add_argument("--height", type=int, default=None)
    parser.add_argument("--fps", type=int, default=None)
    parser.add_argument("--cad-ply", type=Path, default=REPO_ROOT / "assets" / "cad" / "lego_like_20mm_block_points.ply")
    parser.add_argument("--output", type=Path, default=Path("/tmp/openarm_block_cad_icp.json"))
    parser.add_argument("--debug-image", type=Path, default=Path("/tmp/openarm_block_cad_icp_debug.png"))
    parser.add_argument("--debug-pcd-dir", type=Path, default=REPO_ROOT / "logs" / "cad_icp")
    parser.add_argument("--voxel-size-mm", type=float, default=0.8)
    parser.add_argument("--icp-threshold-mm", type=float, default=4.0)
    parser.add_argument("--depth-cluster-window-m", type=float, default=0.08)
    parser.add_argument("--min-points", type=int, default=80)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    voxel_size = float(args.voxel_size_mm) / 1000.0
    threshold = float(args.icp_threshold_mm) / 1000.0

    assembly_cfg = load_yaml(REPO_ROOT / "config" / "air_bimanual_assembly.yaml")["air_bimanual_assembly"]
    object_cfg = assembly_cfg["objects"][args.block]
    nominal_size = float(object_cfg.get("nominal_size_xyz_m", [0.02, 0.02, 0.02])[0])

    observed_points, detection, color, object_uv, _ = capture_observed_points(args)
    normal = np.asarray([0.0, 0.0, -1.0], dtype=np.float64)
    offset_d = float(np.median(observed_points[:, 2]))
    init_result = estimate_block_pose_from_points(
        block=args.block,
        points_base=observed_points,
        plane_normal=normal,
        plane_offset_d=offset_d,
        nominal_size_m=nominal_size,
        connector_cfg=object_cfg.get("connector"),
    )
    init_transform = init_result.T_base_block

    cad = load_cad_model(args.cad_ply, voxel_size)
    observed = preprocess(make_pcd(observed_points), voxel_size)
    icp = run_icp(cad, observed, init_transform, threshold)

    transformed_cad = o3d.geometry.PointCloud(cad)
    transformed_cad.transform(icp.transformation)
    stamp = now_stamp()
    pcd_dir = args.debug_pcd_dir / stamp
    pcd_dir.mkdir(parents=True, exist_ok=True)
    o3d.io.write_point_cloud(str(pcd_dir / "observed_camera.ply"), observed)
    o3d.io.write_point_cloud(str(pcd_dir / "cad_aligned_camera.ply"), transformed_cad)

    payload = {
        "stage": "cad_icp_pose_baseline",
        "block": args.block,
        "frame_id": "camera_color_optical_frame",
        "camera_serial": args.serial,
        "cad_ply": str(args.cad_ply),
        "detection": detection,
        "num_observed_points_raw": int(observed_points.shape[0]),
        "num_observed_points_downsampled": int(len(observed.points)),
        "num_cad_points_downsampled": int(len(cad.points)),
        "initial_pose": pose_result_to_dict(init_result),
        "icp": {
            "fitness": float(icp.fitness),
            "inlier_rmse": float(icp.inlier_rmse),
            "threshold_m": threshold,
            "T_camera_block": np.asarray(icp.transformation).tolist(),
        },
        "connector_candidates_camera": connector_candidates_from_block_pose(np.asarray(icp.transformation)),
        "connector_poses_camera": connector_poses_from_cad(np.asarray(icp.transformation)),
        "cad_pose_result": CadPoseResult.from_transform(
            block=args.block,
            frame_id="camera_color_optical_frame",
            backend="cad_icp",
            T_camera_block=np.asarray(icp.transformation),
            confidence=float(icp.fitness),
            quality={
                "fitness": float(icp.fitness),
                "inlier_rmse": float(icp.inlier_rmse),
                "threshold_m": threshold,
            },
        ).to_dict(),
        "debug": {
            "observed_pcd": str(pcd_dir / "observed_camera.ply"),
            "aligned_cad_pcd": str(pcd_dir / "cad_aligned_camera.ply"),
        },
    }
    args.output.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    debug = color.copy()
    x, y, w, h = detection["bbox"]
    cv2.rectangle(debug, (int(x), int(y)), (int(x + w), int(y + h)), (40, 220, 40), 2)
    for u, v in object_uv[:: max(1, len(object_uv) // 300)]:
        cv2.circle(debug, (int(u), int(v)), 1, (0, 0, 255), -1)
    cv2.putText(
        debug,
        f"CAD ICP fitness={icp.fitness:.3f} rmse={icp.inlier_rmse * 1000.0:.2f}mm",
        (12, 28),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.65,
        (40, 220, 40),
        2,
    )
    cv2.imwrite(str(args.debug_image), debug)

    print(json.dumps(payload, ensure_ascii=False))
    print(f"saved: {args.output}")
    print(f"debug_image: {args.debug_image}")
    print(f"debug_pcd_dir: {pcd_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
