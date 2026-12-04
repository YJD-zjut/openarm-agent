#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "src"))

from perception.cube50_pose import upward_table_plane
from scripts.estimate_block_pointcloud import (RGBDCapture, active_eye_to_hand_calibration_path,
                                               sample_bbox_points, transform_points)
from scripts.fit_workspace_plane import fit_plane


def fit_table_points(points: np.ndarray, old_normal: np.ndarray, *, seed: int = 0,
                     iterations: int = 250, tolerance_m: float = 0.006) -> dict:
    if len(points) < 300:
        raise ValueError("too few valid table depth points")
    rng = np.random.default_rng(seed)
    best_inliers = np.zeros(len(points), dtype=bool)
    for _ in range(iterations):
        sample = points[rng.choice(len(points), size=3, replace=False)]
        normal = np.cross(sample[1] - sample[0], sample[2] - sample[0])
        length = float(np.linalg.norm(normal))
        if length < 1e-6:
            continue
        normal /= length
        if normal[2] < 0:
            normal = -normal
        if float(normal @ old_normal) < np.cos(np.deg2rad(15)):
            continue
        residual = np.abs((points - sample[0]) @ normal)
        inliers = residual < tolerance_m
        if np.count_nonzero(inliers) > np.count_nonzero(best_inliers):
            best_inliers = inliers
    if np.count_nonzero(best_inliers) < max(300, int(.4 * len(points))):
        raise ValueError("no dominant horizontal table plane")
    normal, offset, centroid, rms = fit_plane(points[best_inliers])
    table_points = points[best_inliers]
    return {
        "normal": normal.tolist(),
        "offset_d": offset,
        "centroid": centroid.tolist(),
        "rms_m": rms,
        "observed_table_xyz_p01": np.percentile(table_points, 1, axis=0).tolist(),
        "observed_table_xyz_p99": np.percentile(table_points, 99, axis=0).tolist(),
        "sampled_points": int(len(points)),
        "inlier_points": int(np.count_nonzero(best_inliers)),
        "inlier_fraction": float(np.mean(best_inliers)),
        "normal_change_deg": float(np.rad2deg(np.arccos(np.clip(normal @ old_normal, -1., 1.)))),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Read-only D415 tabletop plane diagnostic; never writes calibration")
    parser.add_argument("--frames", type=int, default=8)
    parser.add_argument("--roi", type=int, nargs=4, default=[220, 170, 620, 450],
                        metavar=("X1", "Y1", "X2", "Y2"))
    parser.add_argument("--output", type=Path, default=REPO_ROOT / "logs" / "cube50_table_diagnostic.json")
    parser.add_argument("--calibration", type=Path, default=active_eye_to_hand_calibration_path(),
                        help="Chest camera extrinsic YAML (defaults to config/calibration.yaml)")
    args = parser.parse_args()
    if args.frames < 1 or args.roi[2] <= args.roi[0] or args.roi[3] <= args.roi[1]:
        parser.error("invalid frames or ROI")

    cfg = yaml.safe_load((REPO_ROOT / "config" / "cube50_perception.yaml").read_text())["cube50_perception"]
    calibration = yaml.safe_load(args.calibration.read_text())
    old_plane = yaml.safe_load((REPO_ROOT / "config" / "calibration.yaml").read_text())[
        "eye_to_hand"]["workspace_plane"]
    old_normal, old_offset = upward_table_plane(old_plane["normal"], old_plane["offset_d"])
    intrinsics = calibration["camera_intrinsics"]
    base_camera = np.asarray(calibration["calibration"]["T_base_camera"]["matrix"], dtype=float)
    x1, y1, x2, y2 = args.roi
    camera = RGBDCapture(640, 480, 30, serial=cfg["camera_serial"])
    results = []
    camera.start()
    try:
        for frame in range(args.frames + 5):
            _, depth = camera.read()
            if frame < 5:
                continue
            points_camera, _ = sample_bbox_points([x1, y1, x2 - x1, y2 - y1], depth,
                                                   intrinsics, camera.depth_scale, 4, 0.)
            points_base = transform_points(base_camera, points_camera)
            result = fit_table_points(points_base, old_normal, seed=frame)
            result["old_plane_height_at_new_centroid_m"] = float(
                np.asarray(result["centroid"]) @ old_normal + old_offset)
            results.append(result)
    finally:
        camera.stop()

    offsets = np.asarray([item["old_plane_height_at_new_centroid_m"] for item in results])
    angles = np.asarray([item["normal_change_deg"] for item in results])
    payload = {
        "camera": "chest_d415", "calibration_updated": False, "roi_xyxy": args.roi,
        "calibration_file": str(args.calibration),
        "old_plane": {"normal": old_normal.tolist(), "offset_d": old_offset},
        "frames": results,
        "summary": {
            "old_plane_height_offset_median_m": float(np.median(offsets)),
            "old_plane_height_offset_std_m": float(np.std(offsets)),
            "normal_change_median_deg": float(np.median(angles)),
            "table_fit_rms_median_m": float(np.median([x["rms_m"] for x in results])),
            "inlier_fraction_median": float(np.median([x["inlier_fraction"] for x in results])),
        },
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"summary": payload["summary"], "output": str(args.output)}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
