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

from calibration.transform_utils import compose_transforms, invert_transform, matrix_from_dict, matrix_to_dict  # noqa: E402


def load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def load_yaml(path: Path) -> dict[str, Any]:
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}


def matrix_from_pose_payload(payload: dict[str, Any]) -> np.ndarray:
    if payload.get("matrix") is not None:
        return np.asarray(payload["matrix"], dtype=np.float64)
    matrix = np.eye(4, dtype=np.float64)
    matrix[:3, :3] = Rotation.from_quat(payload["quaternion_xyzw"]).as_matrix()
    matrix[:3, 3] = np.asarray(payload["translation_xyz"], dtype=np.float64)
    return matrix


def peg_frame_in_block(peg_tip_offset_m: float, yaw_about_peg_rad: float) -> np.ndarray:
    matrix = np.eye(4, dtype=np.float64)
    matrix[:3, :3] = Rotation.from_euler("z", yaw_about_peg_rad).as_matrix()
    matrix[:3, 3] = np.asarray([0.0, 0.0, peg_tip_offset_m], dtype=np.float64)
    return matrix


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Calibrate T_tcp_peg from current TCP TF JSON and FoundationPose red block pose."
    )
    parser.add_argument("--red-pose-json", type=Path, required=True)
    parser.add_argument("--tcp-pose-json", type=Path, required=True, help="Output from scripts/read_tf_pose.py")
    parser.add_argument("--output", type=Path, default=Path("/tmp/openarm_tcp_to_peg_calibration.json"))
    parser.add_argument("--eye-to-hand", type=Path, default=REPO_ROOT / "config" / "eye_to_hand_calibration.yaml")
    parser.add_argument("--peg-tip-offset-m", type=float, default=0.014, help="Block center to peg tip along local +Z.")
    parser.add_argument(
        "--yaw-about-peg-rad",
        type=float,
        default=0.0,
        help="Optional yaw around peg axis. Translation is calibrated; yaw remains arbitrary unless constrained.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    red_pose = load_json(args.red_pose_json)
    tcp_pose = load_json(args.tcp_pose_json)
    eye_cfg = load_yaml(args.eye_to_hand)

    T_base_camera = matrix_from_dict(eye_cfg["calibration"]["T_base_camera"])
    T_camera_block = np.asarray(red_pose["T_camera_block"], dtype=np.float64)
    T_block_peg = peg_frame_in_block(args.peg_tip_offset_m, args.yaw_about_peg_rad)
    T_base_peg = compose_transforms(T_base_camera, T_camera_block, T_block_peg)
    T_base_tcp = matrix_from_pose_payload(tcp_pose)
    T_tcp_peg = compose_transforms(invert_transform(T_base_tcp), T_base_peg)

    payload = {
        "stage": "tcp_to_peg_calibration",
        "red_pose_json": str(args.red_pose_json),
        "tcp_pose_json": str(args.tcp_pose_json),
        "base_frame": tcp_pose.get("base_frame", "openarm_body_link0"),
        "tcp_link": tcp_pose.get("target_link", "openarm_right_hand_tcp"),
        "peg_frame_definition": {
            "origin": "red block peg tip",
            "axis": "red block local +Z",
            "peg_tip_offset_m": float(args.peg_tip_offset_m),
            "yaw_about_peg_rad": float(args.yaw_about_peg_rad),
            "note": "Translation is observable from one pose. Yaw around peg axis is arbitrary for a round peg.",
        },
        "T_base_tcp": matrix_to_dict(T_base_tcp),
        "T_base_peg": matrix_to_dict(T_base_peg),
        "T_tcp_peg": matrix_to_dict(T_tcp_peg),
        "tcp_to_peg_xyz_m": T_tcp_peg[:3, 3].astype(float).tolist(),
        "tcp_to_peg_rpy_xyz_rad": Rotation.from_matrix(T_tcp_peg[:3, :3]).as_euler("xyz").astype(float).tolist(),
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(
        "tcp_to_peg_xyz_m="
        f"{[round(float(v), 4) for v in payload['tcp_to_peg_xyz_m']]} "
        f"rpy={ [round(float(v), 4) for v in payload['tcp_to_peg_rpy_xyz_rad']] }"
    )
    print(f"saved: {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
