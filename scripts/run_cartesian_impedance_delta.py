#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import math
import os
import sys
import time
from pathlib import Path

import numpy as np
import rclpy
import yaml
from builtin_interfaces.msg import Duration
from control_msgs.action import FollowJointTrajectory
from control_msgs.msg import JointTrajectoryControllerState
from geometry_msgs.msg import PoseStamped
from rclpy.action import ActionClient
from rclpy.node import Node
from scipy.spatial.transform import Rotation
from sensor_msgs.msg import JointState
from std_msgs.msg import Float64MultiArray
from trajectory_msgs.msg import JointTrajectory, JointTrajectoryPoint


REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))

from src.controllers import SerialChainKinematics  # noqa: E402
from src.controllers.ros2_control_cli import (  # noqa: E402
    activate_controller,
    deactivate_controller,
    ensure_controller_loaded,
)


class CartesianImpedanceDelta(Node):
    def __init__(self, args: argparse.Namespace, config: dict) -> None:
        super().__init__("run_cartesian_impedance_delta")
        self.args = args
        self.config = config
        self.arm_side = args.arm_side
        self.joint_names = [
            f"openarm_{self.arm_side}_joint{index}" for index in range(1, 8)
        ]
        suffix = str(config["controller_suffix"])
        self.controller = f"{self.arm_side}_{suffix}"
        self.current_joints: np.ndarray | None = None
        self.current_jtc_reference: np.ndarray | None = None
        self.last_joint_state_time = 0.0
        self.last_diagnostics: np.ndarray | None = None
        self.last_diagnostics_time = 0.0
        self.maximum_reported_effort = 0.0
        self.maximum_reported_effort_per_joint = np.zeros(7, dtype=np.float64)
        self.guide_feedback_maximum_reference_offset = 0.0
        self.guide_feedback_minimum_target_error = float("inf")
        self.guide_feedback_start: np.ndarray | None = None
        self.guide_feedback_target: np.ndarray | None = None
        self.activated = False

        self.create_subscription(JointState, "/joint_states", self._on_joint_state, 50)
        self.create_subscription(
            JointTrajectoryControllerState,
            f"/{self.arm_side}_joint_trajectory_controller/controller_state",
            self._on_jtc_state,
            50,
        )
        self.create_subscription(
            Float64MultiArray,
            f"/{self.controller}/diagnostics",
            self._on_diagnostics,
            20,
        )
        self.publisher = self.create_publisher(
            PoseStamped,
            f"/{self.controller}/target_pose",
            10,
        )
        self.jtc_action_client = ActionClient(
            self,
            FollowJointTrajectory,
            f"/{self.arm_side}_joint_trajectory_controller/follow_joint_trajectory",
        )
        self.kinematics = SerialChainKinematics.from_urdf_file(
            config["urdf_path"],
            arm_side=self.arm_side,
            base_link=config["base_frame"],
            tip_link=f"openarm_{self.arm_side}_hand_tcp",
        )

    def _on_joint_state(self, message: JointState) -> None:
        index_by_name = {name: index for index, name in enumerate(message.name)}
        values: list[float] = []
        for name in self.joint_names:
            index = index_by_name.get(name)
            if index is None or index >= len(message.position):
                return
            values.append(float(message.position[index]))
        self.current_joints = np.asarray(values, dtype=np.float64)
        self.last_joint_state_time = time.monotonic()

    def _on_diagnostics(self, message: Float64MultiArray) -> None:
        if len(message.data) != 13:
            return
        self.last_diagnostics = np.asarray(message.data, dtype=np.float64)
        self.last_diagnostics_time = time.monotonic()
        self.maximum_reported_effort = max(
            self.maximum_reported_effort,
            float(message.data[5]),
        )
        self.maximum_reported_effort_per_joint = np.maximum(
            self.maximum_reported_effort_per_joint,
            np.abs(np.asarray(message.data[6:13], dtype=np.float64)),
        )

    def _on_jtc_state(self, message: JointTrajectoryControllerState) -> None:
        if len(message.reference.positions) != len(self.joint_names):
            return
        self.current_jtc_reference = np.asarray(
            message.reference.positions, dtype=np.float64
        )

    def _on_jtc_guide_feedback(self, message) -> None:
        if self.guide_feedback_start is None or self.guide_feedback_target is None:
            return
        desired = np.asarray(message.feedback.desired.positions, dtype=np.float64)
        if desired.shape != self.guide_feedback_start.shape:
            return
        self.guide_feedback_maximum_reference_offset = max(
            self.guide_feedback_maximum_reference_offset,
            float(np.max(np.abs(desired - self.guide_feedback_start))),
        )
        self.guide_feedback_minimum_target_error = min(
            self.guide_feedback_minimum_target_error,
            float(np.max(np.abs(desired - self.guide_feedback_target))),
        )

    def spin_for(self, duration_sec: float) -> None:
        deadline = time.monotonic() + duration_sec
        while rclpy.ok() and time.monotonic() < deadline:
            rclpy.spin_once(self, timeout_sec=0.02)

    def wait_for_joint_state(self, timeout_sec: float = 3.0) -> np.ndarray:
        deadline = time.monotonic() + timeout_sec
        while rclpy.ok() and time.monotonic() < deadline:
            rclpy.spin_once(self, timeout_sec=0.05)
            if self.current_joints is not None:
                return self.current_joints.copy()
        raise RuntimeError("Timed out waiting for complete /joint_states")

    def target_from_delta(self, start_transform: np.ndarray) -> np.ndarray:
        translation = np.asarray([self.args.dx, self.args.dy, self.args.dz])
        rotation_vector = np.radians(
            [self.args.droll_deg, self.args.dpitch_deg, self.args.dyaw_deg]
        )
        if float(np.linalg.norm(translation)) > float(self.config["max_translation_m"]):
            raise RuntimeError("Requested translation exceeds configured safety limit")
        if float(np.linalg.norm(rotation_vector)) > float(self.config["max_rotation_rad"]):
            raise RuntimeError("Requested rotation exceeds configured safety limit")

        target = start_transform.copy()
        delta_rotation = Rotation.from_rotvec(rotation_vector).as_matrix()
        if self.args.frame == "tcp":
            target[:3, 3] += start_transform[:3, :3] @ translation
            target[:3, :3] = start_transform[:3, :3] @ delta_rotation
        else:
            target[:3, 3] += translation
            target[:3, :3] = delta_rotation @ start_transform[:3, :3]
        if float(target[2, 3]) < float(self.config["minimum_tcp_z_m"]):
            raise RuntimeError("Target TCP is below the configured minimum height")
        return target

    def make_pose_message(self, target: np.ndarray) -> PoseStamped:
        quaternion = Rotation.from_matrix(target[:3, :3]).as_quat()
        message = PoseStamped()
        message.header.frame_id = str(self.config["base_frame"])
        message.pose.position.x = float(target[0, 3])
        message.pose.position.y = float(target[1, 3])
        message.pose.position.z = float(target[2, 3])
        message.pose.orientation.x = float(quaternion[0])
        message.pose.orientation.y = float(quaternion[1])
        message.pose.orientation.z = float(quaternion[2])
        message.pose.orientation.w = float(quaternion[3])
        return message

    def solve_position_guide(
        self, start_joints: np.ndarray, target_transform: np.ndarray
    ) -> np.ndarray:
        joints = start_joints.copy()
        damping = 0.03
        for _ in range(20):
            current = self.kinematics.forward(joints)
            position_error = target_transform[:3, 3] - current[:3, 3]
            orientation_error = Rotation.from_matrix(
                target_transform[:3, :3] @ current[:3, :3].T
            ).as_rotvec()
            error = np.concatenate([position_error, orientation_error])
            if (
                float(np.linalg.norm(position_error)) <= 2e-5
                and float(np.linalg.norm(orientation_error)) <= 2e-4
            ):
                break
            jacobian = self.kinematics.numerical_jacobian(joints)
            singular_values = np.linalg.svd(jacobian, compute_uv=False)
            if float(singular_values[-1]) < 1e-4:
                raise RuntimeError("Position guide refused near singularity")
            delta = jacobian.T @ np.linalg.solve(
                jacobian @ jacobian.T + damping * damping * np.eye(6),
                error,
            )
            maximum_step = float(np.max(np.abs(delta)))
            if maximum_step > 0.003:
                delta *= 0.003 / maximum_step
            joints += delta

        maximum_offset = float(np.max(np.abs(joints - start_joints)))
        if maximum_offset > 0.01:
            raise RuntimeError("Position guide exceeds 0.01 rad joint offset limit")
        if not self.kinematics.within_limits(joints, margin=0.02):
            raise RuntimeError("Position guide violates joint-limit margin")
        return joints

    @staticmethod
    def set_duration(message: Duration, seconds: float) -> None:
        whole_seconds = int(seconds)
        message.sec = whole_seconds
        message.nanosec = int(round((seconds - whole_seconds) * 1e9))

    def send_joint_guide_action(
        self,
        start_joints: np.ndarray,
        target_joints: np.ndarray,
        move_duration_sec: float,
        hold_duration_sec: float,
        track_feedback: bool = False,
    ):
        if not self.jtc_action_client.wait_for_server(timeout_sec=2.0):
            raise RuntimeError("JTC FollowJointTrajectory action is unavailable")

        goal = FollowJointTrajectory.Goal()
        goal.trajectory = JointTrajectory()
        goal.trajectory.joint_names = list(self.joint_names)

        start_point = JointTrajectoryPoint()
        start_point.positions = start_joints.tolist()
        start_point.velocities = [0.0] * len(self.joint_names)
        self.set_duration(start_point.time_from_start, 0.10)

        target_point = JointTrajectoryPoint()
        target_point.positions = target_joints.tolist()
        target_point.velocities = [0.0] * len(self.joint_names)
        self.set_duration(target_point.time_from_start, move_duration_sec)

        hold_point = JointTrajectoryPoint()
        hold_point.positions = target_joints.tolist()
        hold_point.velocities = [0.0] * len(self.joint_names)
        self.set_duration(
            hold_point.time_from_start,
            move_duration_sec + hold_duration_sec,
        )
        goal.trajectory.points = [start_point, target_point, hold_point]
        goal.goal_time_tolerance = Duration(sec=5, nanosec=0)

        if track_feedback:
            self.guide_feedback_start = start_joints.copy()
            self.guide_feedback_target = target_joints.copy()
            self.guide_feedback_maximum_reference_offset = 0.0
            self.guide_feedback_minimum_target_error = float("inf")
        future = self.jtc_action_client.send_goal_async(
            goal,
            feedback_callback=(
                self._on_jtc_guide_feedback if track_feedback else None
            ),
        )
        rclpy.spin_until_future_complete(self, future, timeout_sec=2.0)
        if not future.done():
            raise RuntimeError("Timed out waiting for JTC goal response")
        goal_handle = future.result()
        if goal_handle is None or not goal_handle.accepted:
            raise RuntimeError("JTC position-guide goal was rejected")
        return goal_handle, goal_handle.get_result_async()

    def activate(self) -> None:
        ensure_controller_loaded(self.controller)
        activate_controller(self.controller)
        self.activated = True
        self.spin_for(0.20)

    def deactivate(self) -> None:
        if not self.activated:
            return
        deactivate_controller(self.controller)
        self.activated = False

    def run(self) -> dict:
        start_joints = self.wait_for_joint_state()
        start_transform = self.kinematics.forward(start_joints)
        target_transform = self.target_from_delta(start_transform)
        guide_joints = (
            self.solve_position_guide(start_joints, target_transform)
            if self.args.hybrid_position_guide
            else start_joints.copy()
        )
        requested_translation = float(
            np.linalg.norm(target_transform[:3, 3] - start_transform[:3, 3])
        )
        translation_delta = target_transform[:3, 3] - start_transform[:3, 3]
        translation_direction = (
            translation_delta / requested_translation
            if requested_translation > 1e-12
            else np.zeros(3, dtype=np.float64)
        )
        peak_tcp_displacement = 0.0
        peak_projected_translation = 0.0
        minimum_projected_translation = 0.0
        minimum_target_translation_error = requested_translation
        tcp_at_peak_projection = start_transform[:3, 3].copy()
        maximum_jtc_reference_offset = 0.0
        minimum_jtc_reference_guide_error = float("inf")
        print(
            "plan: "
            f"controller={self.controller} "
            f"start_xyz={np.round(start_transform[:3, 3], 6).tolist()} "
            f"target_xyz={np.round(target_transform[:3, 3], 6).tolist()} "
            f"translation_mm={requested_translation * 1000.0:.3f} "
            f"guide_max_delta_deg="
            f"{np.degrees(np.max(np.abs(guide_joints - start_joints))):.4f}",
            flush=True,
        )
        if not self.args.execute:
            return {"mode": "plan_only"}

        target_message = self.make_pose_message(target_transform)
        final_diagnostics: np.ndarray | None = None
        guide_result_before_hold: dict | None = None
        try:
            self.activate()
            period = 1.0 / float(self.config["publish_rate_hz"])
            command_duration_sec = (
                float(self.args.command_duration_sec)
                if self.args.command_duration_sec is not None
                else float(self.config["command_duration_sec"])
            )
            if self.args.hybrid_position_guide:
                _, guide_result_future = self.send_joint_guide_action(
                    start_joints,
                    guide_joints,
                    move_duration_sec=max(
                        0.35, min(0.8, command_duration_sec * 0.65)
                    ),
                    hold_duration_sec=command_duration_sec + 1.0,
                    track_feedback=True,
                )
            deadline = time.monotonic() + command_duration_sec
            while rclpy.ok() and time.monotonic() < deadline:
                cycle_start = time.monotonic()
                target_message.header.stamp = self.get_clock().now().to_msg()
                self.publisher.publish(target_message)
                rclpy.spin_once(self, timeout_sec=0.0)
                if self.current_joints is not None:
                    sampled_tcp = self.kinematics.forward(self.current_joints)[:3, 3]
                    sampled_delta = sampled_tcp - start_transform[:3, 3]
                    sampled_displacement = float(np.linalg.norm(sampled_delta))
                    sampled_projection = float(sampled_delta @ translation_direction)
                    minimum_projected_translation = min(
                        minimum_projected_translation, sampled_projection
                    )
                    target_error = float(
                        np.linalg.norm(target_transform[:3, 3] - sampled_tcp)
                    )
                    peak_tcp_displacement = max(
                        peak_tcp_displacement, sampled_displacement
                    )
                    minimum_target_translation_error = min(
                        minimum_target_translation_error, target_error
                    )
                    if sampled_projection > peak_projected_translation:
                        peak_projected_translation = sampled_projection
                        tcp_at_peak_projection = sampled_tcp.copy()
                if self.current_jtc_reference is not None:
                    maximum_jtc_reference_offset = max(
                        maximum_jtc_reference_offset,
                        float(
                            np.max(
                                np.abs(self.current_jtc_reference - start_joints)
                            )
                        ),
                    )
                    minimum_jtc_reference_guide_error = min(
                        minimum_jtc_reference_guide_error,
                        float(
                            np.max(
                                np.abs(self.current_jtc_reference - guide_joints)
                            )
                        ),
                    )
                remaining = period - (time.monotonic() - cycle_start)
                if remaining > 0.0:
                    time.sleep(remaining)

            hold_joints = (
                self.current_joints.copy()
                if self.current_joints is not None
                else start_joints.copy()
            )
            if self.args.hybrid_position_guide:
                if guide_result_future.done():
                    wrapped_result = guide_result_future.result()
                    guide_result_before_hold = {
                        "completed": True,
                        "status": int(wrapped_result.status),
                        "error_code": int(wrapped_result.result.error_code),
                        "error_string": str(wrapped_result.result.error_string),
                    }
                else:
                    guide_result_before_hold = {
                        "completed": False,
                        "status": None,
                        "error_code": None,
                        "error_string": "",
                    }
            if self.args.hybrid_position_guide:
                self.send_joint_guide_action(
                    hold_joints,
                    hold_joints,
                    move_duration_sec=0.25,
                    hold_duration_sec=1.0,
                    track_feedback=False,
                )
            watchdog_deadline = time.monotonic() + float(
                self.config["watchdog_observation_sec"]
            )
            while rclpy.ok() and time.monotonic() < watchdog_deadline:
                rclpy.spin_once(self, timeout_sec=0.02)
            final_diagnostics = (
                None
                if self.last_diagnostics is None
                else self.last_diagnostics.copy()
            )
            if final_diagnostics is None:
                raise RuntimeError("No impedance controller diagnostics received")
            if final_diagnostics[0] != 0.0:
                raise RuntimeError("Controller command did not become stale")
            if final_diagnostics[1] != 1.0:
                raise RuntimeError("Controller reported a safety-envelope violation")
            if final_diagnostics[5] > float(self.config["zero_effort_tolerance_nm"]):
                raise RuntimeError(
                    "Watchdog did not return effort command to zero tolerance"
                )
        finally:
            self.deactivate()

        final_joints = self.wait_for_joint_state()
        final_transform = self.kinematics.forward(final_joints)
        result = {
            "mode": "execute",
            "start_tcp_xyz": start_transform[:3, 3].tolist(),
            "target_tcp_xyz": target_transform[:3, 3].tolist(),
            "final_tcp_xyz": final_transform[:3, 3].tolist(),
            "actual_tcp_delta_m": (
                final_transform[:3, 3] - start_transform[:3, 3]
            ).tolist(),
            "position_guide_enabled": bool(self.args.hybrid_position_guide),
            "position_guide_joint_delta_rad": (
                guide_joints - start_joints
            ).tolist(),
            "maximum_jtc_reference_offset_rad": maximum_jtc_reference_offset,
            "minimum_jtc_reference_guide_error_rad": (
                None
                if not np.isfinite(minimum_jtc_reference_guide_error)
                else minimum_jtc_reference_guide_error
            ),
            "jtc_guide_result_before_hold": guide_result_before_hold,
            "jtc_feedback_maximum_reference_offset_rad": (
                self.guide_feedback_maximum_reference_offset
            ),
            "jtc_feedback_minimum_target_error_rad": (
                None
                if not np.isfinite(self.guide_feedback_minimum_target_error)
                else self.guide_feedback_minimum_target_error
            ),
            "command_peak_tcp_displacement_m": peak_tcp_displacement,
            "command_peak_projected_translation_m": peak_projected_translation,
            "command_minimum_projected_translation_m": (
                minimum_projected_translation
            ),
            "command_minimum_target_translation_error_m": (
                minimum_target_translation_error
            ),
            "command_tcp_at_peak_projection_xyz": tcp_at_peak_projection.tolist(),
            "maximum_reported_effort_nm": self.maximum_reported_effort,
            "maximum_reported_effort_per_joint_nm": (
                self.maximum_reported_effort_per_joint.tolist()
            ),
            "final_reported_effort_nm": float(final_diagnostics[5]),
            "watchdog_cleared": True,
        }
        print(json.dumps(result, indent=2), flush=True)
        return result


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run a bounded Cartesian impedance target with watchdog verification."
    )
    parser.add_argument("--arm-side", choices=["left", "right"], default="right")
    parser.add_argument("--frame", choices=["base", "tcp"], default="base")
    parser.add_argument("--dx", type=float, default=0.0)
    parser.add_argument("--dy", type=float, default=0.0)
    parser.add_argument("--dz", type=float, default=0.0)
    parser.add_argument("--droll-deg", type=float, default=0.0)
    parser.add_argument("--dpitch-deg", type=float, default=0.0)
    parser.add_argument("--dyaw-deg", type=float, default=0.0)
    parser.add_argument(
        "--command-duration-sec",
        type=float,
        help="Override command streaming duration; real-hardware maximum is 2 seconds.",
    )
    parser.add_argument(
        "--hybrid-position-guide",
        action="store_true",
        help="Stream a bounded differential-IK target through the active JTC.",
    )
    parser.add_argument(
        "--config",
        type=Path,
        default=REPO_ROOT / "config" / "cartesian_impedance.yaml",
    )
    parser.add_argument("--output", type=Path)
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("--allow-execute", action="store_true")
    parser.add_argument(
        "--simulation",
        action="store_true",
        help="Allow disabled-config execution only on a non-default ROS domain.",
    )
    parser.add_argument(
        "--zero-delta-validation",
        action="store_true",
        help="Allow a disabled-config real test only when every requested delta is exactly zero.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if args.execute and not args.allow_execute:
        raise SystemExit("--execute requires --allow-execute")
    domain_id = os.environ.get("ROS_DOMAIN_ID", "0")
    if args.simulation and domain_id in {"", "0"}:
        raise SystemExit("--simulation requires a non-default ROS_DOMAIN_ID")
    requested_delta = (
        args.dx,
        args.dy,
        args.dz,
        args.droll_deg,
        args.dpitch_deg,
        args.dyaw_deg,
    )
    if args.zero_delta_validation and any(value != 0.0 for value in requested_delta):
        raise SystemExit("--zero-delta-validation requires every delta to be exactly zero")
    if args.command_duration_sec is not None and not (
        0.1 <= args.command_duration_sec <= 2.0
    ):
        raise SystemExit("--command-duration-sec must be within [0.1, 2.0]")

    config = yaml.safe_load(args.config.read_text(encoding="utf-8"))[
        "cartesian_impedance"
    ]
    if (
        args.execute
        and not bool(config.get("enabled", False))
        and not args.simulation
        and not args.zero_delta_validation
    ):
        raise SystemExit(
            "Cartesian impedance execution is disabled in config/cartesian_impedance.yaml"
        )

    rclpy.init()
    node = CartesianImpedanceDelta(args, config)
    try:
        result = node.run()
        if args.output and args.execute:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
        return 0
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    raise SystemExit(main())
