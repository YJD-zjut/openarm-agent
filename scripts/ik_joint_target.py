#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import math
import os
import sys
import time
from pathlib import Path


def sanitize_python_path() -> None:
    blocked_markers = (
        "/home/yjd/openarm_ws/.pydeps",
        "/usr/local/lib/python3.10/dist-packages",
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
from scipy.optimize import least_squares
from scipy.spatial.transform import Rotation
from sensor_msgs.msg import JointState
from std_msgs.msg import Float64MultiArray
from urdf_parser_py.urdf import URDF
import subprocess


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


class IkJointTargetNode(Node):
    def __init__(
        self,
        arm_side: str,
        target_xyz: list[float],
        target_rpy: list[float],
        orientation_mode: str,
        publish_hz: float,
        move_duration: float,
        settle_time: float,
        orientation_weight: float,
        regularization_weight: float,
        send_target: bool,
        seed_joints: list[float] | None = None,
    ):
        super().__init__("ik_joint_target_sender")
        self.arm_side = arm_side
        self.target_xyz = np.asarray(target_xyz, dtype=np.float64)
        self.target_rpy = target_rpy
        self.orientation_mode = orientation_mode
        self.publish_hz = publish_hz
        self.move_duration = move_duration
        self.settle_time = settle_time
        self.orientation_weight = orientation_weight
        self.regularization_weight = regularization_weight
        self.send_target = send_target
        self.seed_joints = np.asarray(seed_joints, dtype=np.float64) if seed_joints is not None else None

        prefix = "openarm_left_" if arm_side == "left" else "openarm_right_"
        self.joint_names = [f"{prefix}joint{i}" for i in range(1, 8)]
        self.ee_frame = f"{prefix}hand"
        self.base_frame = "openarm_body_link0"
        topic = (
            "/left_forward_position_controller/commands"
            if arm_side == "left"
            else "/right_forward_position_controller/commands"
        )
        self.publisher = self.create_publisher(Float64MultiArray, topic, 10)
        self.create_subscription(JointState, "/joint_states", self._on_joint_state, 10)
        self.current_joints: list[float] | None = None
        self.robot = self._load_robot_model()
        self.chain = self._build_chain()
        self.target_rotation = None
        self.lower_bounds, self.upper_bounds = self._extract_bounds()
        self.get_logger().info(
            f"IK target {arm_side} xyz={[round(v, 4) for v in target_xyz]} "
            f"rpy={[round(v, 4) for v in target_rpy]} orientation_mode={orientation_mode} -> {topic}"
        )

    def _load_robot_model(self) -> URDF:
        xacro_path = "/home/yjd/openarm_ws/src/openarm_description/urdf/robot/v10.urdf.xacro"
        urdf_xml = subprocess.check_output(["xacro", xacro_path, "bimanual:=true"], text=True)
        return URDF.from_xml_string(urdf_xml)

    def _build_chain(self):
        child_to_joint = {joint.child: joint for joint in self.robot.joints}
        chain = []
        current = self.ee_frame
        while current != self.base_frame:
            joint = child_to_joint.get(current)
            if joint is None:
                raise RuntimeError(f"FK/IK chain build failed: could not connect {self.base_frame} -> {self.ee_frame}")
            chain.append(joint)
            current = joint.parent
        chain.reverse()
        return chain

    def _extract_bounds(self):
        lower = []
        upper = []
        for joint in self.chain:
            if joint.joint_type in ("revolute", "continuous", "prismatic"):
                if joint.limit is not None and joint.joint_type != "continuous":
                    lower.append(float(joint.limit.lower))
                    upper.append(float(joint.limit.upper))
                else:
                    lower.append(-math.pi)
                    upper.append(math.pi)
        return np.asarray(lower, dtype=np.float64), np.asarray(upper, dtype=np.float64)

    def _on_joint_state(self, msg: JointState) -> None:
        positions = []
        for joint_name in self.joint_names:
            try:
                idx = msg.name.index(joint_name)
            except ValueError:
                return
            positions.append(float(msg.position[idx]))
        self.current_joints = positions

    def _wait_for_current_joints(self, timeout_sec: float = 2.0) -> np.ndarray:
        deadline = time.perf_counter() + timeout_sec
        while rclpy.ok() and time.perf_counter() < deadline:
            rclpy.spin_once(self, timeout_sec=0.1)
            if self.current_joints is not None:
                return np.asarray(self.current_joints, dtype=np.float64)
        raise RuntimeError("Timed out waiting for /joint_states before IK solve.")

    def forward_kinematics(self, joints: np.ndarray) -> np.ndarray:
        transform = np.eye(4, dtype=np.float64)
        joint_idx = 0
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
                axis = list(joint.axis) if joint.axis is not None else [0.0, 0.0, 1.0]
                transform = transform @ matrix_from_axis_angle(axis, float(joints[joint_idx]))
                joint_idx += 1
            elif joint.joint_type == "prismatic":
                axis = list(joint.axis) if joint.axis is not None else [0.0, 0.0, 1.0]
                transform = transform @ matrix_from_axis_translation(axis, float(joints[joint_idx]))
                joint_idx += 1
        return transform

    def _residuals(self, joints: np.ndarray, seed: np.ndarray, orientation_weight: float) -> np.ndarray:
        transform = self.forward_kinematics(joints)
        pos_res = transform[:3, 3] - self.target_xyz
        current_rot = transform[:3, :3]
        rot_delta = Rotation.from_matrix(current_rot.T @ self.target_rotation).as_rotvec()
        reg = joints - seed
        return np.concatenate(
            [
                pos_res,
                orientation_weight * rot_delta,
                self.regularization_weight * reg,
            ]
        )

    def _solve_once(self, seed: np.ndarray, orientation_weight: float) -> tuple[np.ndarray, float]:
        if self.orientation_mode == "preserve_current":
            self.target_rotation = self.forward_kinematics(seed)[:3, :3].copy()
        else:
            self.target_rotation = Rotation.from_euler("xyz", self.target_rpy).as_matrix()
        result = least_squares(
            self._residuals,
            seed,
            bounds=(self.lower_bounds, self.upper_bounds),
            args=(seed, orientation_weight),
            xtol=1e-6,
            ftol=1e-6,
            gtol=1e-6,
            max_nfev=400,
        )
        if not result.success:
            raise RuntimeError(f"IK solve failed: {result.message}")
        solution = result.x
        transform = self.forward_kinematics(solution)
        pos_error = np.linalg.norm(transform[:3, 3] - self.target_xyz)
        return solution, pos_error

    def solve_ik(self, seed: np.ndarray) -> np.ndarray:
        attempts = [self.orientation_weight]
        if self.orientation_mode == "preserve_current":
            attempts.append(0.0)
        best_solution = None
        best_error = float("inf")
        best_weight = None
        for orientation_weight in attempts:
            solution, pos_error = self._solve_once(seed, orientation_weight)
            if pos_error < best_error:
                best_solution = solution
                best_error = pos_error
                best_weight = orientation_weight
            if pos_error <= 0.03:
                break
        if best_solution is None:
            raise RuntimeError("IK solve failed to produce any candidate solution.")
        self.get_logger().info(
            f"Best IK position error: {best_error:.4f} m (orientation_weight={best_weight})"
        )
        if best_error > 0.05:
            raise RuntimeError(f"IK solution position error too large: {best_error:.4f} m")
        return best_solution

    def _publish_target(self, joints: list[float], duration: float) -> None:
        msg = Float64MultiArray()
        msg.data = joints
        period = 1.0 / self.publish_hz if self.publish_hz > 0 else 0.05
        end_time = time.perf_counter() + duration
        while rclpy.ok() and time.perf_counter() < end_time:
            self.publisher.publish(msg)
            rclpy.spin_once(self, timeout_sec=0.0)
            time.sleep(period)

    def run(self) -> None:
        start = self._wait_for_current_joints()
        seed = self.seed_joints if self.seed_joints is not None else start
        solved = self.solve_ik(seed)
        self.get_logger().info(f"Solved joints: {[round(v, 4) for v in solved.tolist()]}")
        self.solved_joints = solved.tolist()
        self.start_joints = start.tolist()
        self.seed_joints_used = seed.tolist()
        if not self.send_target:
            return
        if self.move_duration > 0:
            period = 1.0 / self.publish_hz if self.publish_hz > 0 else 0.05
            steps = max(2, int(self.move_duration / period))
            for step in range(1, steps + 1):
                alpha = step / steps
                interp = ((1.0 - alpha) * start + alpha * solved).tolist()
                self._publish_target(interp, period)
        self._publish_target(solved.tolist(), self.settle_time)


def parse_args():
    parser = argparse.ArgumentParser(description="Solve IK from current joint state and send a joint target.")
    parser.add_argument("--arm-side", choices=["left", "right"], required=True)
    parser.add_argument("--x", type=float, required=True)
    parser.add_argument("--y", type=float, required=True)
    parser.add_argument("--z", type=float, required=True)
    parser.add_argument("--roll", type=float, default=0.0)
    parser.add_argument("--pitch", type=float, default=0.0)
    parser.add_argument("--yaw", type=float, default=0.0)
    parser.add_argument("--orientation-mode", choices=["fixed", "preserve_current"], default="fixed")
    parser.add_argument("--publish-hz", type=float, default=50.0)
    parser.add_argument("--move-duration", type=float, default=4.0)
    parser.add_argument("--settle-time", type=float, default=1.0)
    parser.add_argument("--orientation-weight", type=float, default=0.05)
    parser.add_argument("--regularization-weight", type=float, default=0.02)
    parser.add_argument("--no-send", action="store_true")
    parser.add_argument("--output-json", type=Path, default=None)
    parser.add_argument("--seed-joints", type=float, nargs=7, default=None)
    parser.add_argument("--seed-json", type=Path, default=None, help="JSON containing solved_joints to use as IK seed.")
    return parser.parse_args()


def main():
    args = parse_args()
    seed_joints = args.seed_joints
    if args.seed_json is not None:
        seed_payload = json.loads(args.seed_json.read_text(encoding="utf-8"))
        seed_joints = [float(v) for v in seed_payload["solved_joints"]]
    rclpy.init()
    node = IkJointTargetNode(
        arm_side=args.arm_side,
        target_xyz=[args.x, args.y, args.z],
        target_rpy=[args.roll, args.pitch, args.yaw],
        orientation_mode=args.orientation_mode,
        publish_hz=args.publish_hz,
        move_duration=args.move_duration,
        settle_time=args.settle_time,
        orientation_weight=args.orientation_weight,
        regularization_weight=args.regularization_weight,
        send_target=not args.no_send,
        seed_joints=seed_joints,
    )
    try:
        node.run()
        if args.output_json is not None:
            payload = {
                "arm_side": args.arm_side,
                "target_xyz": [args.x, args.y, args.z],
                "target_rpy": [args.roll, args.pitch, args.yaw],
                "orientation_mode": args.orientation_mode,
                "start_joints": node.start_joints,
                "seed_joints": node.seed_joints_used,
                "solved_joints": node.solved_joints,
            }
            args.output_json.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()
