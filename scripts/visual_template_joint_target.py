#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import math
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any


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
        os.environ["PYTHONPATH"] = ":".join(
            entry
            for entry in pythonpath.split(":")
            if entry and not any(marker in entry for marker in blocked_markers)
        )


sanitize_python_path()

import numpy as np
import rclpy
import yaml
import tf2_ros
from builtin_interfaces.msg import Duration
from control_msgs.action import FollowJointTrajectory
from control_msgs.msg import JointTolerance
from moveit_msgs.action import MoveGroup
from moveit_msgs.msg import Constraints, JointConstraint, RobotState
from rclpy.action import ActionClient
from rclpy.node import Node
from scipy.optimize import least_squares
from scipy.spatial.transform import Rotation
from sensor_msgs.msg import JointState
from trajectory_msgs.msg import JointTrajectoryPoint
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


def matrix_from_axis_translation(axis: list[float], distance: float) -> np.ndarray:
    axis_vec = np.asarray(axis, dtype=np.float64)
    norm = np.linalg.norm(axis_vec)
    if norm < 1e-12:
        return np.eye(4, dtype=np.float64)
    matrix = np.eye(4, dtype=np.float64)
    matrix[:3, 3] = axis_vec / norm * distance
    return matrix


def set_duration(duration_msg, seconds: float) -> None:
    seconds = max(0.0, float(seconds))
    whole = int(seconds)
    duration_msg.sec = whole
    duration_msg.nanosec = int(round((seconds - whole) * 1e9))
    if duration_msg.nanosec >= 1_000_000_000:
        duration_msg.sec += 1
        duration_msg.nanosec -= 1_000_000_000


def load_teaching_point(path: Path, point_name: str) -> np.ndarray:
    payload = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    spec = payload.get("teaching_points", {}).get("points", {}).get(point_name)
    if not spec:
        raise KeyError(f"Teaching point '{point_name}' not found in {path}")
    joints = spec.get("joints_rad", {})
    return np.asarray([float(joints[f"joint_{idx}"]) for idx in range(1, 8)], dtype=np.float64)


class TemplateJointTarget(Node):
    def __init__(
        self,
        arm_side: str,
        target_xyz: np.ndarray,
        template_joints: np.ndarray,
        target_link: str,
        execute: bool,
        move_duration: float,
        settle_time: float,
        position_weight: float,
        orientation_weight: float,
        regularization_weight: float,
        max_template_delta: float,
        joint_goal_tolerance: float,
        tcp_verify_tolerance: float,
    ) -> None:
        super().__init__("visual_template_joint_target")
        self.arm_side = arm_side
        self.target_xyz = target_xyz
        self.template_joints = template_joints
        self.target_link = target_link
        self.execute = execute
        self.move_duration = move_duration
        self.settle_time = settle_time
        self.position_weight = position_weight
        self.orientation_weight = orientation_weight
        self.regularization_weight = regularization_weight
        self.max_template_delta = max_template_delta
        self.joint_goal_tolerance = joint_goal_tolerance
        self.tcp_verify_tolerance = tcp_verify_tolerance
        self.base_frame = "openarm_body_link0"
        prefix = f"openarm_{arm_side}_"
        self.joint_names = [f"{prefix}joint{idx}" for idx in range(1, 8)]
        self.current_joints: np.ndarray | None = None
        self.create_subscription(JointState, "/joint_states", self._on_joint_state, 10)
        self.trajectory_client = ActionClient(
            self,
            FollowJointTrajectory,
            f"/{arm_side}_joint_trajectory_controller/follow_joint_trajectory",
        )
        self.move_group_client = ActionClient(self, MoveGroup, "/move_action")
        self.tf_buffer = tf2_ros.Buffer()
        self.tf_listener = tf2_ros.TransformListener(self.tf_buffer, self)
        self.robot = self._load_robot_model()
        self.chain = self._build_chain()
        self.lower_bounds, self.upper_bounds = self._extract_bounds()
        self.template_tf = self.forward_kinematics(self.template_joints)
        self.template_rotation = self.template_tf[:3, :3].copy()
        self.done = False
        self.success = False
        self.plan_done = False
        self.plan_success = False

    def _load_robot_model(self) -> URDF:
        xacro_path = "/home/yjd/openarm_ws/src/openarm_description/urdf/robot/v10.urdf.xacro"
        urdf_xml = subprocess.check_output(["xacro", xacro_path, "bimanual:=true"], text=True)
        return URDF.from_xml_string(urdf_xml)

    def _build_chain(self) -> list[Any]:
        child_to_joint = {joint.child: joint for joint in self.robot.joints}
        chain: list[Any] = []
        current = self.target_link
        while current != self.base_frame:
            joint = child_to_joint.get(current)
            if joint is None:
                raise RuntimeError(f"Cannot connect {self.base_frame} -> {self.target_link}")
            chain.append(joint)
            current = joint.parent
        chain.reverse()
        return chain

    def _extract_bounds(self) -> tuple[np.ndarray, np.ndarray]:
        lower = []
        upper = []
        for joint in self.chain:
            if joint.name not in self.joint_names:
                continue
            if joint.limit is not None and joint.joint_type != "continuous":
                lower.append(float(joint.limit.lower))
                upper.append(float(joint.limit.upper))
            else:
                lower.append(-math.pi)
                upper.append(math.pi)
        return np.asarray(lower, dtype=np.float64), np.asarray(upper, dtype=np.float64)

    def _on_joint_state(self, msg: JointState) -> None:
        values = []
        for joint_name in self.joint_names:
            try:
                values.append(float(msg.position[msg.name.index(joint_name)]))
            except ValueError:
                return
        self.current_joints = np.asarray(values, dtype=np.float64)

    def wait_for_current(self, timeout_sec: float = 3.0) -> np.ndarray:
        deadline = time.monotonic() + timeout_sec
        while rclpy.ok() and time.monotonic() < deadline:
            rclpy.spin_once(self, timeout_sec=0.1)
            if self.current_joints is not None:
                return self.current_joints.copy()
        raise RuntimeError("Timed out waiting for /joint_states")

    def forward_kinematics(self, joints: np.ndarray) -> np.ndarray:
        transform = np.eye(4, dtype=np.float64)
        joint_values = {name: float(value) for name, value in zip(self.joint_names, joints)}
        for joint in self.chain:
            xyz = list(joint.origin.xyz) if joint.origin is not None and joint.origin.xyz is not None else [0, 0, 0]
            rpy = list(joint.origin.rpy) if joint.origin is not None and joint.origin.rpy is not None else [0, 0, 0]
            transform = transform @ matrix_from_xyz_rpy(xyz, rpy)
            if joint.joint_type in ("revolute", "continuous"):
                transform = transform @ matrix_from_axis_angle(
                    list(joint.axis) if joint.axis is not None else [0, 0, 1],
                    joint_values.get(joint.name, 0.0),
                )
            elif joint.joint_type == "prismatic":
                transform = transform @ matrix_from_axis_translation(
                    list(joint.axis) if joint.axis is not None else [0, 0, 1],
                    joint_values.get(joint.name, 0.0),
                )
        return transform

    def residuals(self, joints: np.ndarray) -> np.ndarray:
        transform = self.forward_kinematics(joints)
        pos_res = self.position_weight * (transform[:3, 3] - self.target_xyz)
        rot_res = self.orientation_weight * Rotation.from_matrix(
            transform[:3, :3].T @ self.template_rotation
        ).as_rotvec()
        reg_res = self.regularization_weight * (joints - self.template_joints)
        return np.concatenate([pos_res, rot_res, reg_res])

    def solve(self) -> np.ndarray:
        lower = np.maximum(self.lower_bounds + 1e-6, self.template_joints - self.max_template_delta)
        upper = np.minimum(self.upper_bounds - 1e-6, self.template_joints + self.max_template_delta)
        if np.any(lower >= upper):
            raise RuntimeError("Template joint posture is outside the permitted local IK bounds")
        initial = np.clip(
            self.template_joints,
            lower,
            upper,
        )
        result = least_squares(
            self.residuals,
            initial,
            bounds=(lower, upper),
            max_nfev=600,
            xtol=1e-7,
            ftol=1e-7,
            gtol=1e-7,
        )
        if not result.success:
            raise RuntimeError(f"Template IK failed: {result.message}")
        solved = result.x
        solved_tf = self.forward_kinematics(solved)
        pos_error = float(np.linalg.norm(solved_tf[:3, 3] - self.target_xyz))
        max_delta = float(np.max(np.abs(solved - self.template_joints)))
        print(f"template_tcp_xyz: {[round(float(v), 4) for v in self.template_tf[:3, 3]]}")
        print(f"target_tcp_xyz  : {[round(float(v), 4) for v in self.target_xyz]}")
        print(f"solved_tcp_xyz  : {[round(float(v), 4) for v in solved_tf[:3, 3]]}")
        print(f"position_error_m: {pos_error:.4f}")
        print(f"max_delta_from_template_deg: {math.degrees(max_delta):.2f}")
        print(f"solved_joints_deg: {[round(math.degrees(float(v)), 1) for v in solved]}")
        if pos_error > 0.025:
            raise RuntimeError(f"Template IK position error too large: {pos_error:.4f} m")
        if max_delta > self.max_template_delta:
            raise RuntimeError(
                f"Template IK moved too far from template: {math.degrees(max_delta):.1f} deg"
            )
        return solved

    def execute_solution(self, target_joints: np.ndarray) -> None:
        if not self.trajectory_client.wait_for_server(timeout_sec=10.0):
            raise RuntimeError("Trajectory controller action is not available")
        start = self.wait_for_current()
        goal = FollowJointTrajectory.Goal()
        goal.trajectory.joint_names = list(self.joint_names)
        start_point = JointTrajectoryPoint()
        start_point.positions = start.tolist()
        set_duration(start_point.time_from_start, 0.0)
        target_point = JointTrajectoryPoint()
        target_point.positions = target_joints.tolist()
        set_duration(target_point.time_from_start, self.move_duration)
        hold_point = JointTrajectoryPoint()
        hold_point.positions = target_joints.tolist()
        hold_point.velocities = [0.0] * len(target_joints)
        set_duration(hold_point.time_from_start, self.move_duration + max(0.0, self.settle_time))
        goal.trajectory.points = [start_point, target_point, hold_point]
        # The real OpenArm controller often tracks slowly under gravity. A short
        # goal-time tolerance aborts otherwise usable trajectories before the arm
        # finishes moving, especially for large visual-template offsets.
        goal.goal_time_tolerance = Duration(sec=int(max(10.0, self.settle_time)), nanosec=0)
        for joint_name in self.joint_names:
            goal.goal_tolerance.append(
                JointTolerance(name=joint_name, position=self.joint_goal_tolerance, velocity=0.08, acceleration=0.0)
            )
        future = self.trajectory_client.send_goal_async(goal)
        future.add_done_callback(self._on_goal_response)

    def check_moveit_plan(self, target_joints: np.ndarray) -> bool:
        current = self.wait_for_current()
        if not self.move_group_client.wait_for_server(timeout_sec=10.0):
            raise RuntimeError("MoveIt /move_action is not available")
        goal = MoveGroup.Goal()
        goal.request.group_name = f"{self.arm_side}_arm"
        start_state = RobotState()
        start_state.joint_state.name = list(self.joint_names)
        start_state.joint_state.position = [float(v) for v in current]
        start_state.is_diff = False
        goal.request.start_state = start_state
        constraints = Constraints()
        constraints.name = "visual_template_joint_target"
        for joint_name, position in zip(self.joint_names, target_joints):
            constraint = JointConstraint()
            constraint.joint_name = joint_name
            constraint.position = float(position)
            constraint.tolerance_above = 0.04
            constraint.tolerance_below = 0.04
            constraint.weight = 1.0
            constraints.joint_constraints.append(constraint)
        goal.request.goal_constraints = [constraints]
        goal.request.num_planning_attempts = 20
        goal.request.allowed_planning_time = 10.0
        goal.request.max_velocity_scaling_factor = 0.12
        goal.request.max_acceleration_scaling_factor = 0.08
        goal.planning_options.plan_only = True
        future = self.move_group_client.send_goal_async(goal)
        future.add_done_callback(self._on_plan_goal_response)
        deadline = time.monotonic() + 15.0
        while rclpy.ok() and not self.plan_done and time.monotonic() < deadline:
            rclpy.spin_once(self, timeout_sec=0.1)
        if not self.plan_done:
            raise RuntimeError("Timed out waiting for MoveIt plan check")
        print(f"moveit_plan_check: {'ok' if self.plan_success else 'failed'}")
        return self.plan_success

    def _on_plan_goal_response(self, future) -> None:
        goal_handle = future.result()
        if not goal_handle.accepted:
            self.get_logger().error("MoveIt plan check goal rejected")
            self.plan_done = True
            self.plan_success = False
            return
        goal_handle.get_result_async().add_done_callback(self._on_plan_result)

    def _on_plan_result(self, future) -> None:
        result = future.result().result
        self.plan_success = result.error_code.val == result.error_code.SUCCESS
        if not self.plan_success:
            self.get_logger().error(f"MoveIt plan check failed: error_code={result.error_code.val}")
        else:
            points = result.planned_trajectory.joint_trajectory.points
            self.get_logger().info(f"MoveIt plan check succeeded with {len(points)} points")
        self.plan_done = True

    def _on_goal_response(self, future) -> None:
        goal_handle = future.result()
        if not goal_handle.accepted:
            self.get_logger().error("Trajectory goal rejected")
            self.done = True
            self.success = False
            return
        goal_handle.get_result_async().add_done_callback(self._on_result)

    def _on_result(self, future) -> None:
        result = future.result().result
        controller_ok = result.error_code == result.SUCCESSFUL
        if not controller_ok:
            self.get_logger().error(
                f"FollowJointTrajectory failed: error_code={result.error_code}, error_string={result.error_string}"
            )
            self.success = False
            self.done = True
            return
        self.success = self.verify_actual_tcp()
        self.done = True

    def verify_actual_tcp(self) -> bool:
        deadline = time.monotonic() + 3.0
        while rclpy.ok() and time.monotonic() < deadline:
            rclpy.spin_once(self, timeout_sec=0.05)
            try:
                transform = self.tf_buffer.lookup_transform(
                    self.base_frame,
                    self.target_link,
                    rclpy.time.Time(),
                    timeout=rclpy.duration.Duration(seconds=0.1),
                )
            except Exception:
                continue
            actual = np.asarray(
                [
                    transform.transform.translation.x,
                    transform.transform.translation.y,
                    transform.transform.translation.z,
                ],
                dtype=np.float64,
            )
            error = float(np.linalg.norm(actual - self.target_xyz))
            print(f"actual_tcp_xyz : {[round(float(v), 4) for v in actual]}")
            print(f"actual_error_m : {error:.4f}")
            if error > self.tcp_verify_tolerance:
                self.get_logger().error(
                    f"Actual TCP is too far from target: {error:.4f} m > {self.tcp_verify_tolerance:.4f} m"
                )
                return False
            self.get_logger().info("Template visual target reached and TF-verified")
            return True
        self.get_logger().error("Could not verify actual TCP by TF")
        return False


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Move using visual XY with a teaching-point posture template.")
    parser.add_argument("--arm-side", choices=["right", "left"], default="right")
    parser.add_argument("--template-point", default="approach")
    parser.add_argument("--teaching-points", type=Path, default=REPO_ROOT / "config" / "teaching_points.yaml")
    parser.add_argument("--template-joints", type=float, nargs=7,
                        help="Use an explicit measured seven-joint posture as the IK template")
    parser.add_argument("--target-link", default="openarm_right_hand_tcp")
    parser.add_argument("--x", type=float, required=True)
    parser.add_argument("--y", type=float, required=True)
    parser.add_argument("--z", type=float, required=True)
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("--output-json", type=Path)
    parser.add_argument("--skip-moveit-plan-check", action="store_true")
    parser.add_argument("--move-duration", type=float, default=10.0)
    parser.add_argument("--settle-time", type=float, default=5.0)
    parser.add_argument("--position-weight", type=float, default=30.0)
    parser.add_argument("--orientation-weight", type=float, default=2.0)
    parser.add_argument("--regularization-weight", type=float, default=0.25)
    parser.add_argument("--max-template-delta-deg", type=float, default=20.0)
    parser.add_argument("--joint-goal-tolerance", type=float, default=0.025)
    parser.add_argument("--tcp-verify-tolerance", type=float, default=0.005)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    template_joints = (np.asarray(args.template_joints, dtype=np.float64)
                       if args.template_joints is not None else
                       load_teaching_point(args.teaching_points, args.template_point))
    target_xyz = np.asarray([args.x, args.y, args.z], dtype=np.float64)
    rclpy.init()
    node = TemplateJointTarget(
        arm_side=args.arm_side,
        target_xyz=target_xyz,
        template_joints=template_joints,
        target_link=args.target_link,
        execute=args.execute,
        move_duration=args.move_duration,
        settle_time=args.settle_time,
        position_weight=args.position_weight,
        orientation_weight=args.orientation_weight,
        regularization_weight=args.regularization_weight,
        max_template_delta=math.radians(args.max_template_delta_deg),
        joint_goal_tolerance=args.joint_goal_tolerance,
        tcp_verify_tolerance=args.tcp_verify_tolerance,
    )
    try:
        solved = node.solve()
        if args.output_json is not None:
            payload = {
                "arm_side": args.arm_side,
                "template_point": args.template_point,
                "target_link": args.target_link,
                "target_xyz": [float(v) for v in target_xyz],
                "solved_joints_rad": [float(v) for v in solved],
                "solved_joints_deg": [math.degrees(float(v)) for v in solved],
            }
            args.output_json.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
            print(f"saved_solution_json: {args.output_json}")
        if not args.skip_moveit_plan_check:
            if not node.check_moveit_plan(solved):
                return 1
        if not args.execute:
            print("plan_only: solved template target, not executing")
            return 0
        node.execute_solution(solved)
        deadline = time.monotonic() + args.move_duration + args.settle_time + 10.0
        while rclpy.ok() and not node.done and time.monotonic() < deadline:
            rclpy.spin_once(node, timeout_sec=0.1)
        if not node.done:
            raise RuntimeError("Timed out waiting for trajectory result")
        return 0 if node.success else 1
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    raise SystemExit(main())
