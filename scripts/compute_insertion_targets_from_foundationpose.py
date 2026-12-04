#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

import numpy as np
import yaml
from scipy.spatial.transform import Rotation

REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_ROOT = REPO_ROOT / "src"
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))

from calibration.transform_utils import matrix_from_dict, matrix_to_dict, transform_point  # noqa: E402


SIDE_FACES = ("+x", "-x", "+y", "-y")


def load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def load_yaml(path: Path) -> dict[str, Any]:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def normalize(vec: np.ndarray) -> np.ndarray:
    arr = np.asarray(vec, dtype=np.float64)
    norm = float(np.linalg.norm(arr))
    if norm < 1e-12:
        raise ValueError(f"Cannot normalize near-zero vector: {arr.tolist()}")
    return arr / norm


def transform_axis(matrix: np.ndarray, axis: list[float] | np.ndarray) -> np.ndarray:
    return normalize(np.asarray(matrix, dtype=np.float64)[:3, :3] @ np.asarray(axis, dtype=np.float64))


def point_plane_height(point: np.ndarray, normal: np.ndarray, offset_d: float) -> float:
    return float(np.dot(point, normal) + offset_d)


def make_frame_from_peg_axis(peg_axis: np.ndarray, reference_up: np.ndarray) -> np.ndarray:
    """Build a right-handed frame whose local +Z is the desired red peg axis."""
    z_axis = normalize(peg_axis)
    ref = normalize(reference_up)
    if abs(float(np.dot(z_axis, ref))) > 0.92:
        ref = np.asarray([1.0, 0.0, 0.0], dtype=np.float64)
    x_axis = normalize(np.cross(ref, z_axis))
    y_axis = normalize(np.cross(z_axis, x_axis))
    rot = np.eye(3, dtype=np.float64)
    rot[:, 0] = x_axis
    rot[:, 1] = y_axis
    rot[:, 2] = z_axis
    return rot


def matrix_from_rotation_translation(rotation: np.ndarray, translation: np.ndarray) -> np.ndarray:
    matrix = np.eye(4, dtype=np.float64)
    matrix[:3, :3] = np.asarray(rotation, dtype=np.float64)
    matrix[:3, 3] = np.asarray(translation, dtype=np.float64)
    return matrix


def choose_candidates(
    pose: dict[str, Any],
    *,
    T_base_camera: np.ndarray | None,
    table_normal_base: np.ndarray | None,
    table_offset_d: float | None,
    pre_insert_offset_m: float,
    insert_offset_m: float,
    min_pre_insert_height_m: float,
    min_horizontal_score: float,
) -> list[dict[str, Any]]:
    holes = pose["connector_candidates_camera"]["holes"]
    candidates: list[dict[str, Any]] = []

    if T_base_camera is None:
        frame_id = pose.get("frame_id", "camera_color_optical_frame")
        reference_up = np.asarray([0.0, -1.0, 0.0], dtype=np.float64)
    else:
        frame_id = "openarm_body_link0"
        reference_up = normalize(table_normal_base if table_normal_base is not None else np.asarray([0.0, 0.0, 1.0]))

    for face in SIDE_FACES:
        hole = holes[face]
        center_camera = np.asarray(hole["center_xyz"], dtype=np.float64)
        outward_camera = normalize(np.asarray(hole["axis_xyz"], dtype=np.float64))
        peg_axis_camera = -outward_camera

        pre_tip_camera = center_camera + outward_camera * pre_insert_offset_m
        insert_tip_camera = center_camera + outward_camera * insert_offset_m

        if T_base_camera is None:
            center = center_camera
            outward = outward_camera
            peg_axis = peg_axis_camera
            pre_tip = pre_tip_camera
            insert_tip = insert_tip_camera
            horizontal_score = 1.0 - abs(float(outward[1]))
            pre_insert_height_m = None
        else:
            center = transform_point(T_base_camera, center_camera)
            outward = transform_axis(T_base_camera, outward_camera)
            peg_axis = -outward
            pre_tip = transform_point(T_base_camera, pre_tip_camera)
            insert_tip = transform_point(T_base_camera, insert_tip_camera)
            table_normal = normalize(table_normal_base if table_normal_base is not None else np.asarray([0.0, 0.0, 1.0]))
            horizontal_score = 1.0 - abs(float(np.dot(outward, table_normal)))
            pre_insert_height_m = point_plane_height(pre_tip, table_normal, float(table_offset_d or 0.0))

        rotation = make_frame_from_peg_axis(peg_axis, reference_up)
        pre_insert_T = matrix_from_rotation_translation(rotation, pre_tip)
        insert_T = matrix_from_rotation_translation(rotation, insert_tip)
        peg_target_T = matrix_from_rotation_translation(rotation, center)

        height_ok = True if pre_insert_height_m is None else pre_insert_height_m >= min_pre_insert_height_m
        horizontal_ok = horizontal_score >= min_horizontal_score
        eligible = bool(height_ok and horizontal_ok)

        score = horizontal_score
        if pre_insert_height_m is not None:
            score += min(0.05, max(-0.2, pre_insert_height_m))
        if not eligible:
            score -= 1.0

        candidates.append(
            {
                "face": face,
                "eligible": eligible,
                "score": float(score),
                "checks": {
                    "horizontal_score": float(horizontal_score),
                    "min_horizontal_score": float(min_horizontal_score),
                    "pre_insert_height_m": pre_insert_height_m,
                    "min_pre_insert_height_m": float(min_pre_insert_height_m),
                    "height_ok": bool(height_ok),
                    "horizontal_ok": bool(horizontal_ok),
                },
                "target_frame_id": frame_id,
                "hole": {
                    "center_xyz": center.astype(float).tolist(),
                    "outward_axis_xyz": outward.astype(float).tolist(),
                },
                "red_peg_target": {
                    "peg_axis_xyz": peg_axis.astype(float).tolist(),
                    "tip_at_hole_center_xyz": center.astype(float).tolist(),
                    "T_frame_peg_target": matrix_to_dict(peg_target_T),
                },
                "waypoints": {
                    "pre_insert_tip_xyz": pre_tip.astype(float).tolist(),
                    "insert_tip_xyz": insert_tip.astype(float).tolist(),
                    "pre_insert_offset_m": float(pre_insert_offset_m),
                    "insert_offset_m": float(insert_offset_m),
                    "T_frame_pre_insert": matrix_to_dict(pre_insert_T),
                    "T_frame_insert": matrix_to_dict(insert_T),
                },
            }
        )

    return sorted(candidates, key=lambda item: item["score"], reverse=True)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Compute dry-run insertion targets from a target block FoundationPose result."
    )
    parser.add_argument("--target-json", type=Path, required=True, help="Target/blue block standardized pose JSON.")
    parser.add_argument("--output", type=Path, default=Path("/tmp/openarm_insertion_targets_dryrun.json"))
    parser.add_argument("--frame", choices=["base", "camera"], default="base")
    parser.add_argument("--eye-to-hand", type=Path, default=REPO_ROOT / "config" / "eye_to_hand_calibration.yaml")
    parser.add_argument("--calibration", type=Path, default=REPO_ROOT / "config" / "calibration.yaml")
    parser.add_argument("--pre-insert-offset-m", type=float, default=0.045)
    parser.add_argument("--insert-offset-m", type=float, default=0.002)
    parser.add_argument("--min-pre-insert-height-m", type=float, default=0.025)
    parser.add_argument("--min-horizontal-score", type=float, default=0.65)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    pose = load_json(args.target_json)

    T_base_camera = None
    table_normal_base = None
    table_offset_d = None
    if args.frame == "base":
        eye_cfg = load_yaml(args.eye_to_hand)
        calibration_cfg = load_yaml(args.calibration)
        T_base_camera = matrix_from_dict(eye_cfg["calibration"]["T_base_camera"])
        plane = calibration_cfg["eye_to_hand"]["workspace_plane"]
        table_normal_base = normalize(np.asarray(plane.get("normal", [0.0, 0.0, 1.0]), dtype=np.float64))
        table_offset_d = float(plane.get("offset_d", 0.0))

    candidates = choose_candidates(
        pose,
        T_base_camera=T_base_camera,
        table_normal_base=table_normal_base,
        table_offset_d=table_offset_d,
        pre_insert_offset_m=args.pre_insert_offset_m,
        insert_offset_m=args.insert_offset_m,
        min_pre_insert_height_m=args.min_pre_insert_height_m,
        min_horizontal_score=args.min_horizontal_score,
    )

    payload = {
        "stage": "insertion_target_dryrun",
        "target_json": str(args.target_json),
        "target_block": pose.get("block"),
        "frame": args.frame,
        "rule": {
            "source": "red top peg",
            "target": "blue side hole",
            "excluded_faces": ["-z", "+z"],
            "peg_axis_rule": "red peg +Z should align with negative target hole outward axis",
            "no_robot_motion": True,
        },
        "selected": candidates[0] if candidates else None,
        "candidates": candidates,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    selected = payload["selected"]
    if selected:
        print(
            "selected "
            f"face={selected['face']} eligible={selected['eligible']} "
            f"score={selected['score']:.3f} "
            f"horizontal={selected['checks']['horizontal_score']:.3f} "
            f"pre_tip={np.asarray(selected['waypoints']['pre_insert_tip_xyz']).round(4).tolist()} "
            f"insert_tip={np.asarray(selected['waypoints']['insert_tip_xyz']).round(4).tolist()}"
        )
    print(f"saved: {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
