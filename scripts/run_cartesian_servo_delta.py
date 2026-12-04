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
from rclpy.node import Node
from scipy.spatial.transform import Rotation
from sensor_msgs.msg import JointState
from trajectory_msgs.msg import JointTrajectory, JointTrajectoryPoint


REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))

from src.controllers import (  # noqa: E402
    CartesianServoPolicy,
    SerialChainKinematics,
    ServoConfig,
)
from src.controllers.ros2_control_cli import (  # noqa: E402
    ensure_controller_loaded,
    switch_controllers,
)


def set_duration(message: Duration, seconds: float) -> None:
    whole = int(math.floor(seconds))
    message.sec = whole
    message.nanosec = int(round((seconds - whole) * 1e9))


class CartesianServoDelta(Node):
    def __init__(self, args: argparse.Namespace, config: dict) -> None:
        super().__init__("run_cartesian_servo_delta")
        self.args = args
        self.config = config
        self.arm_side = args.arm_side
        self.joint_names = [
            f"openarm_{self.arm_side}_joint{index}" for index in range(1, 8)
        ]
        self.normal_controller = f"{self.arm_side}_joint_trajectory_controller"
        suffix = str(config["controller_suffix"])
        self.servo_controller = f"{self.arm_side}_{suffix}"
        self.current_joints: np.ndarray | None = None
        self.last_joint_state_time = 0.0
        self.create_subscription(JointState, "/joint_states", self._on_joint_state, 20)
        self.publisher = self.create_publisher(
            JointTrajectory,
            f"/{self.servo_controller}/joint_trajectory",
            10,
        )
        self.kinematics = SerialChainKinematics.from_urdf_file(
            config["urdf_path"],
            arm_side=self.arm_side,
            base_link=config["base_frame"],
            tip_link=f"openarm_{self.arm_side}_hand_tcp",
        )
        self.policy = CartesianServoPolicy(
            self.kinematics,
            ServoConfig(
                linear_gain=float(config["linear_gain"]),
                angular_gain=float(config["angular_gain"]),
                max_linear_speed_mps=float(config["max_linear_speed_mps"]),
                max_angular_speed_radps=float(config["max_angular_speed_radps"]),
                max_joint_speed_radps=float(config["max_joint_speed_radps"]),
                damping=float(config["damping"]),
                position_tolerance_m=float(config["position_tolerance_m"]),
                orientation_tolerance_rad=float(config["orientation_tolerance_rad"]),
                minimum_singular_value=float(config["minimum_singular_value"]),
            ),
        )
        self.switched = False

    def _on_joint_state(self, message: JointState) -> None:
        positions: list[float] = []
        name_to_index = {name: index for index, name in enumerate(message.name)}
        for name in self.joint_names:
            index = name_to_index.get(name)
            if index is None or index >= len(message.position):
                return
            positions.append(float(message.position[index]))
        self.current_joints = np.asarray(positions, dtype=np.float64)
        self.last_joint_state_time = time.monotonic()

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
            raise RuntimeError(
                f"Target TCP z={float(target[2, 3]):.4f}m is below configured minimum"
            )
        return target

    def ensure_servo_controller_loaded(self) -> None:
        ensure_controller_loaded(self.servo_controller)

    def switch_to_servo(self) -> None:
        self.ensure_servo_controller_loaded()
        switch_controllers(self.normal_controller, self.servo_controller)
        self.switched = True
        time.sleep(0.2)

    def switch_to_normal(self) -> None:
        if not self.switched:
            return
        switch_controllers(self.servo_controller, self.normal_controller)
        self.switched = False

    def publish_velocity_segment(
        self,
        joint_positions: np.ndarray,
        joint_velocity: np.ndarray,
        position_error_m: float,
    ) -> None:
        horizon = float(self.config["command_horizon_sec"])
        stop_time = float(self.config["watchdog_stop_sec"])
        max_velocity = float(np.max(np.abs(joint_velocity)))
        breakaway_lead = np.zeros_like(joint_velocity)
        tolerance = float(self.config["position_tolerance_m"])
        full_breakaway_error = float(self.config["breakaway_error_threshold_m"])
        breakaway_scale = np.clip(
            (position_error_m - tolerance)
            / max(full_breakaway_error - tolerance, 1e-9),
            0.0,
            1.0,
        )
        if breakaway_scale > 0.0 and max_velocity > 1e-9:
            breakaway_lead = (
                joint_velocity
                / max_velocity
                * float(self.config["breakaway_position_lead_rad"])
                * float(breakaway_scale)
            )
        first_target = joint_positions + joint_velocity * horizon + breakaway_lead
        stop_target = first_target + 0.5 * joint_velocity * (stop_time - horizon)
        margin = float(self.config["joint_limit_margin_rad"])
        if not self.kinematics.within_limits(first_target, margin):
            raise RuntimeError("Servo command approaches a joint limit")
        if not self.kinematics.within_limits(stop_target, margin):
            raise RuntimeError("Servo watchdog stop approaches a joint limit")

        trajectory = JointTrajectory()
        trajectory.joint_names = list(self.joint_names)
        first = JointTrajectoryPoint()
        first.positions = first_target.tolist()
        first.velocities = joint_velocity.tolist()
        set_duration(first.time_from_start, horizon)
        stop = JointTrajectoryPoint()
        stop.positions = stop_target.tolist()
        stop.velocities = [0.0] * len(self.joint_names)
        set_duration(stop.time_from_start, stop_time)
        trajectory.points = [first, stop]
        self.publisher.publish(trajectory)

    def publish_hold(self, joint_positions: np.ndarray) -> None:
        trajectory = JointTrajectory()
        trajectory.joint_names = list(self.joint_names)
        point = JointTrajectoryPoint()
        point.positions = joint_positions.tolist()
        point.velocities = [0.0] * len(self.joint_names)
        set_duration(point.time_from_start, 0.12)
        trajectory.points = [point]
        self.publisher.publish(trajectory)

    def run(self) -> dict:
        start_joints = self.wait_for_joint_state()
        start_transform = self.kinematics.forward(start_joints)
        target_transform = self.target_from_delta(start_transform)
        initial_command = self.policy.compute(start_joints, target_transform)
        print(
            "plan: "
            f"start_xyz={np.round(start_transform[:3, 3], 6).tolist()} "
            f"target_xyz={np.round(target_transform[:3, 3], 6).tolist()} "
            f"position_error_mm={initial_command.position_error_norm * 1000.0:.3f} "
            f"max_qdot={float(np.max(np.abs(initial_command.joint_velocity))):.5f}rad/s "
            f"sigma_min={float(initial_command.singular_values[-1]):.6f}",
            flush=True,
        )
        if not self.args.execute:
            return {
                "mode": "plan_only",
                "start_tcp_xyz": start_transform[:3, 3].tolist(),
                "target_tcp_xyz": target_transform[:3, 3].tolist(),
            }

        self.switch_to_servo()
        stable_cycles = 0
        deadline = time.monotonic() + float(self.config["timeout_sec"])
        last_report = 0.0
        success = False
        final_command = initial_command
        try:
            while rclpy.ok() and time.monotonic() < deadline:
                cycle_start = time.monotonic()
                rclpy.spin_once(self, timeout_sec=0.0)
                if (
                    self.current_joints is None
                    or cycle_start - self.last_joint_state_time > 0.25
                ):
                    raise RuntimeError("Joint state became stale during servo")
                joints = self.current_joints.copy()
                current_transform = self.kinematics.forward(joints)
                actual_travel = float(
                    np.linalg.norm(current_transform[:3, 3] - start_transform[:3, 3])
                )
                if actual_travel > float(self.config["max_actual_travel_m"]):
                    raise RuntimeError("Actual TCP travel exceeded servo safety envelope")

                final_command = self.policy.compute(joints, target_transform)
                if self.policy.converged(final_command):
                    stable_cycles += 1
                    self.publish_hold(joints)
                    if stable_cycles >= int(self.config["stable_cycles"]):
                        success = True
                        break
                else:
                    stable_cycles = 0
                    self.publish_velocity_segment(
                        joints,
                        final_command.joint_velocity,
                        final_command.position_error_norm,
                    )

                if cycle_start - last_report >= 0.25:
                    print(
                        f"servo position_error_mm={final_command.position_error_norm * 1000.0:.3f} "
                        f"orientation_error_deg={math.degrees(final_command.orientation_error_norm):.3f} "
                        f"max_qdot={float(np.max(np.abs(final_command.joint_velocity))):.5f}",
                        flush=True,
                    )
                    last_report = cycle_start
                period = 1.0 / float(self.config["publish_rate_hz"])
                remaining = period - (time.monotonic() - cycle_start)
                if remaining > 0.0:
                    time.sleep(remaining)
        finally:
            if self.current_joints is not None:
                self.publish_hold(self.current_joints.copy())
                time.sleep(float(self.config["watchdog_stop_sec"]) + 0.05)
            self.switch_to_normal()

        final_joints = self.wait_for_joint_state()
        final_transform = self.kinematics.forward(final_joints)
        result = {
            "mode": "execute",
            "success": success,
            "start_tcp_xyz": start_transform[:3, 3].tolist(),
            "target_tcp_xyz": target_transform[:3, 3].tolist(),
            "actual_tcp_xyz": final_transform[:3, 3].tolist(),
            "position_error_m": float(
                np.linalg.norm(target_transform[:3, 3] - final_transform[:3, 3])
            ),
            "orientation_error_rad": final_command.orientation_error_norm,
            "stable_cycles": stable_cycles,
        }
        print(json.dumps(result, indent=2), flush=True)
        return result


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run a bounded closed-loop Cartesian delta through the dedicated servo JTC."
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
        "--config",
        type=Path,
        default=REPO_ROOT / "config" / "cartesian_servo.yaml",
    )
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("--allow-execute", action="store_true")
    parser.add_argument(
        "--simulation",
        action="store_true",
        help="Allow disabled-config execution only on a non-default ROS domain.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if args.execute and not args.allow_execute:
        raise SystemExit("--execute requires --allow-execute")
    payload = yaml.safe_load(args.config.read_text(encoding="utf-8"))
    config = payload["cartesian_servo"]
    simulation_domain = os.environ.get("ROS_DOMAIN_ID", "0")
    if args.simulation and simulation_domain in {"", "0"}:
        raise SystemExit("--simulation requires a non-default ROS_DOMAIN_ID")
    if (
        args.execute
        and not bool(config.get("enabled", False))
        and not args.simulation
    ):
        raise SystemExit(
            "Cartesian servo execution is disabled in config/cartesian_servo.yaml"
        )
    rclpy.init()
    node = CartesianServoDelta(args, config)
    try:
        result = node.run()
        if not args.execute:
            return 0
        return 0 if result["success"] else 1
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    raise SystemExit(main())
