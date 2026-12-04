#!/usr/bin/env python3
from __future__ import annotations

import argparse
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any


def sanitize_python_path() -> None:
    blocked_markers = (
        "/home/yjd/openarm_ws/.pydeps",
    )
    sys.path[:] = [
        entry for entry in sys.path if not any(marker in (entry or "") for marker in blocked_markers)
    ]
    pythonpath = os.environ.get("PYTHONPATH", "")
    if pythonpath:
        filtered = [
            entry
            for entry in pythonpath.split(":")
            if entry and not any(marker in entry for marker in blocked_markers)
        ]
        os.environ["PYTHONPATH"] = ":".join(filtered)


sanitize_python_path()

import numpy as np
import rclpy
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from scipy.spatial.transform import Rotation
from sensor_msgs.msg import JointState
from urdf_parser_py.urdf import URDF
import yaml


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
    axis_vec = axis_vec / norm
    matrix = np.eye(4, dtype=np.float64)
    matrix[:3, :3] = Rotation.from_rotvec(axis_vec * angle).as_matrix()
    return matrix


def matrix_from_axis_translation(axis: list[float], distance: float) -> np.ndarray:
    axis_vec = np.asarray(axis, dtype=np.float64)
    norm = np.linalg.norm(axis_vec)
    if norm < 1e-12:
        return np.eye(4, dtype=np.float64)
    axis_vec = axis_vec / norm
    matrix = np.eye(4, dtype=np.float64)
    matrix[:3, 3] = axis_vec * distance
    return matrix


class FkDebugger(Node):
    def __init__(self, base_frame: str, ee_frame: str):
        super().__init__("debug_live_fk_pose")
        self.base_frame = base_frame
        self.ee_frame = ee_frame
        self.latest_joint_state: JointState | None = None
        self.create_subscription(JointState, "/joint_states", self._on_joint_state, qos_profile_sensor_data)
        self.robot = self._load_robot_model()
        self.chain = self._build_chain()

    def _on_joint_state(self, msg: JointState) -> None:
        self.latest_joint_state = msg

    def _load_robot_model(self) -> URDF:
        xacro_path = "/home/yjd/openarm_ws/src/openarm_description/urdf/robot/v10.urdf.xacro"
        urdf_xml = subprocess.check_output(["xacro", xacro_path, "bimanual:=true"], text=True)
        return URDF.from_xml_string(urdf_xml)

    def _build_chain(self) -> list[Any]:
        child_to_joint = {joint.child: joint for joint in self.robot.joints}
        chain: list[Any] = []
        current = self.ee_frame
        while current != self.base_frame:
            joint = child_to_joint.get(current)
            if joint is None:
                raise RuntimeError(
                    f"FK chain build failed: could not connect {self.base_frame} -> {self.ee_frame}"
                )
            chain.append(joint)
            current = joint.parent
        chain.reverse()
        return chain

    def _joint_positions_from_msg(self) -> dict[str, float]:
        if self.latest_joint_state is None:
            raise RuntimeError("No /joint_states received yet.")
        return {
            name: position
            for name, position in zip(self.latest_joint_state.name, self.latest_joint_state.position)
        }

    def _joint_positions_from_cli(self) -> dict[str, float]:
        output = subprocess.check_output(
            ["timeout", "3", "ros2", "topic", "echo", "/joint_states", "--once"],
            text=True,
        )
        docs = [doc for doc in yaml.safe_load_all(output) if doc]
        if not docs:
            raise RuntimeError("No /joint_states payload received from ros2 topic echo.")
        payload = docs[0]
        return {
            name: position
            for name, position in zip(payload["name"], payload["position"])
        }

    def fk_from_positions(self, joint_positions: dict[str, float]) -> np.ndarray:
        transform = np.eye(4, dtype=np.float64)
        for joint in self.chain:
            origin_xyz = (
                list(joint.origin.xyz)
                if joint.origin is not None and joint.origin.xyz is not None
                else [0.0, 0.0, 0.0]
            )
            origin_rpy = (
                list(joint.origin.rpy)
                if joint.origin is not None and joint.origin.rpy is not None
                else [0.0, 0.0, 0.0]
            )
            transform = transform @ matrix_from_xyz_rpy(origin_xyz, origin_rpy)

            if joint.joint_type in ("revolute", "continuous"):
                angle = float(joint_positions.get(joint.name, 0.0))
                axis = list(joint.axis) if joint.axis is not None else [0.0, 0.0, 1.0]
                transform = transform @ matrix_from_axis_angle(axis, angle)
            elif joint.joint_type == "prismatic":
                distance = float(joint_positions.get(joint.name, 0.0))
                axis = list(joint.axis) if joint.axis is not None else [0.0, 0.0, 1.0]
                transform = transform @ matrix_from_axis_translation(axis, distance)
        return transform

    def right_arm_vector(self, joint_positions: dict[str, float]) -> list[float]:
        joint_names = [
            "openarm_right_joint1",
            "openarm_right_joint2",
            "openarm_right_joint3",
            "openarm_right_joint4",
            "openarm_right_joint5",
            "openarm_right_joint6",
            "openarm_right_joint7",
        ]
        return [float(joint_positions.get(name, 0.0)) for name in joint_names]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Debug live joint-state and FK updates for eye-to-hand calibration.")
    parser.add_argument("--base-frame", default="openarm_body_link0")
    parser.add_argument("--ee-frame", default="openarm_right_hand")
    parser.add_argument("--samples", type=int, default=20)
    parser.add_argument("--period-sec", type=float, default=0.5)
    return parser.parse_args()


def fmt_vec(values: list[float]) -> str:
    return "[" + ", ".join(f"{v:.4f}" for v in values) + "]"


def main() -> int:
    args = parse_args()
    rclpy.init()
    node = FkDebugger(args.base_frame, args.ee_frame)
    print(f"Debugging FK: base={args.base_frame} ee={args.ee_frame}", flush=True)
    print("Move the right arm by hand and watch whether joints/translation change.", flush=True)
    try:
        for idx in range(1, args.samples + 1):
            deadline = time.monotonic() + args.period_sec
            while time.monotonic() < deadline:
                rclpy.spin_once(node, timeout_sec=0.05)
            try:
                msg_positions = node._joint_positions_from_msg()
                msg_joints = node.right_arm_vector(msg_positions)
                msg_tf = node.fk_from_positions(msg_positions)
                msg_translation = msg_tf[:3, 3].tolist()
            except Exception as exc:
                msg_joints = None
                msg_translation = None
                msg_error = str(exc)
            else:
                msg_error = None

            try:
                cli_positions = node._joint_positions_from_cli()
                cli_joints = node.right_arm_vector(cli_positions)
                cli_tf = node.fk_from_positions(cli_positions)
                cli_translation = cli_tf[:3, 3].tolist()
            except Exception as exc:
                cli_joints = None
                cli_translation = None
                cli_error = str(exc)
            else:
                cli_error = None

            print(f"--- sample {idx} ---", flush=True)
            if msg_error:
                print(f"sub joints: ERROR {msg_error}", flush=True)
            else:
                print(f"sub joints: {fmt_vec(msg_joints)}", flush=True)
                print(f"sub trans : {fmt_vec(msg_translation)}", flush=True)
            if cli_error:
                print(f"cli joints: ERROR {cli_error}", flush=True)
            else:
                print(f"cli joints: {fmt_vec(cli_joints)}", flush=True)
                print(f"cli trans : {fmt_vec(cli_translation)}", flush=True)
    finally:
        node.destroy_node()
        rclpy.shutdown()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
