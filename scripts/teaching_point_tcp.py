#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import subprocess
from pathlib import Path
from typing import Any

import numpy as np
import yaml
from scipy.spatial.transform import Rotation
from urdf_parser_py.urdf import URDF


REPO_ROOT = Path(__file__).resolve().parents[1]


def matrix_from_xyz_rpy(xyz: list[float], rpy: list[float]) -> np.ndarray:
    matrix = np.eye(4, dtype=np.float64)
    matrix[:3, :3] = Rotation.from_euler("xyz", rpy).as_matrix()
    matrix[:3, 3] = np.asarray(xyz, dtype=np.float64)
    return matrix


def matrix_from_axis_angle(axis: list[float], angle: float) -> np.ndarray:
    axis_vec = np.asarray(axis, dtype=np.float64)
    norm = np.linalg.norm(axis_vec)
    if norm < 1e-12:
        return np.eye(4, dtype=np.float64)
    matrix = np.eye(4, dtype=np.float64)
    matrix[:3, :3] = Rotation.from_rotvec(axis_vec / norm * angle).as_matrix()
    return matrix


def load_teaching_point(path: Path, point_name: str) -> np.ndarray:
    payload = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    spec = payload.get("teaching_points", {}).get("points", {}).get(point_name)
    if not spec:
        raise KeyError(f"Teaching point '{point_name}' not found in {path}")
    joints = spec.get("joints_rad", {})
    return np.asarray([float(joints[f"joint_{idx}"]) for idx in range(1, 8)], dtype=np.float64)


def load_robot_model() -> URDF:
    xacro_path = "/home/yjd/openarm_ws/src/openarm_description/urdf/robot/v10.urdf.xacro"
    urdf_xml = subprocess.check_output(["xacro", xacro_path, "bimanual:=true"], text=True)
    return URDF.from_xml_string(urdf_xml)


def build_chain(robot: URDF, base_frame: str, target_link: str) -> list[Any]:
    child_to_joint = {joint.child: joint for joint in robot.joints}
    chain: list[Any] = []
    current = target_link
    while current != base_frame:
        joint = child_to_joint.get(current)
        if joint is None:
            raise RuntimeError(f"Cannot connect {base_frame} -> {target_link}")
        chain.append(joint)
        current = joint.parent
    chain.reverse()
    return chain


def forward_kinematics(
    chain: list[Any],
    joint_names: list[str],
    joints: np.ndarray,
) -> np.ndarray:
    transform = np.eye(4, dtype=np.float64)
    joint_values = {name: float(value) for name, value in zip(joint_names, joints)}
    for joint in chain:
        xyz = list(joint.origin.xyz) if joint.origin is not None and joint.origin.xyz is not None else [0, 0, 0]
        rpy = list(joint.origin.rpy) if joint.origin is not None and joint.origin.rpy is not None else [0, 0, 0]
        transform = transform @ matrix_from_xyz_rpy(xyz, rpy)
        if joint.joint_type in ("revolute", "continuous"):
            transform = transform @ matrix_from_axis_angle(
                list(joint.axis) if joint.axis is not None else [0, 0, 1],
                joint_values.get(joint.name, 0.0),
            )
    return transform


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Print FK TCP pose for a teaching point.")
    parser.add_argument("--arm-side", choices=["right", "left"], default="right")
    parser.add_argument("--point-name", required=True)
    parser.add_argument("--teaching-points", type=Path, default=REPO_ROOT / "config" / "teaching_points.yaml")
    parser.add_argument("--base-frame", default="openarm_body_link0")
    parser.add_argument("--target-link", default="openarm_right_hand_tcp")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    joints = load_teaching_point(args.teaching_points, args.point_name)
    joint_names = [f"openarm_{args.arm_side}_joint{idx}" for idx in range(1, 8)]
    robot = load_robot_model()
    chain = build_chain(robot, args.base_frame, args.target_link)
    tf = forward_kinematics(chain, joint_names, joints)
    quat = Rotation.from_matrix(tf[:3, :3]).as_quat()
    payload = {
        "point_name": args.point_name,
        "base_frame": args.base_frame,
        "target_link": args.target_link,
        "translation_xyz": [float(v) for v in tf[:3, 3]],
        "quaternion_xyzw": [float(v) for v in quat],
    }
    print(json.dumps(payload))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
