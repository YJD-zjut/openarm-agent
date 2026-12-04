from __future__ import annotations

import math
import subprocess
import time

import numpy as np
from builtin_interfaces.msg import Duration
from trajectory_msgs.msg import JointTrajectory, JointTrajectoryPoint

from src.controllers.cartesian_servo import CartesianServoPolicy, ServoConfig
from src.controllers.ros2_control_cli import run_control_command
from src.controllers.serial_chain_kinematics import SerialChainKinematics
from src.teleop.controller_status import (
    RIGHT_TRAJECTORY_CONTROLLERS,
    find_active_right_trajectory_controller,
)


def _set_duration(message: Duration, seconds: float) -> None:
    message.sec = int(math.floor(seconds))
    message.nanosec = int(round((seconds - message.sec) * 1e9))


class RightArmServo:
    """Streams bounded Cartesian-servo joint trajectories to the right arm."""

    def __init__(self, node, cfg: dict, kinematics: SerialChainKinematics) -> None:
        self.node = node
        self.cfg = cfg
        self.kinematics = kinematics
        self.joint_names = [f"openarm_right_joint{i}" for i in range(1, 8)]
        self.publishers = {
            name: node.create_publisher(JointTrajectory, f"/{name}/joint_trajectory", 10)
            for name in RIGHT_TRAJECTORY_CONTROLLERS
        }
        self.active_controller: str | None = None
        self.commanded_joints: np.ndarray | None = None
        self.filtered_velocity: np.ndarray | None = None
        self.policy = CartesianServoPolicy(
            kinematics,
            ServoConfig(
                linear_gain=float(cfg["servo_linear_gain"]),
                angular_gain=float(cfg["servo_angular_gain"]),
                max_linear_speed_mps=float(cfg["servo_max_linear_speed_mps"]),
                max_angular_speed_radps=float(cfg["servo_max_angular_speed_radps"]),
                max_joint_speed_radps=float(cfg["servo_max_joint_speed_radps"]),
                damping=float(cfg["servo_damping"]),
                position_tolerance_m=float(cfg["servo_position_tolerance_m"]),
                orientation_tolerance_rad=float(cfg["servo_orientation_tolerance_rad"]),
                minimum_singular_value=float(cfg["servo_minimum_singular_value"]),
            ),
        )
        self.active = False

    def _find_active_controller(self) -> str:
        status = run_control_command(["list_controllers"])
        return find_active_right_trajectory_controller(status)

    def enable(self, joints: np.ndarray, target: np.ndarray) -> None:
        if self.active:
            return
        self.policy.compute(joints, target)
        self.active_controller = self._find_active_controller()
        tolerance = str(float(self.cfg["controller_stopped_velocity_tolerance_radps"]))
        completed = subprocess.run(
            [
                "ros2",
                "param",
                "set",
                f"/{self.active_controller}",
                "constraints.stopped_velocity_tolerance",
                tolerance,
            ],
            capture_output=True,
            text=True,
        )
        if completed.returncode != 0:
            details = (completed.stderr or completed.stdout).strip()
            raise RuntimeError(f"ros2 param set stopped velocity tolerance failed: {details}")
        self.publisher = self.publishers[self.active_controller]
        self.commanded_joints = np.asarray(joints, dtype=np.float64).copy()
        self.filtered_velocity = np.zeros(7, dtype=np.float64)
        self.active = True

    def _publish_hold(self, joints: np.ndarray) -> None:
        trajectory = JointTrajectory()
        trajectory.joint_names = self.joint_names
        point = JointTrajectoryPoint()
        point.positions = np.asarray(joints, dtype=np.float64).tolist()
        point.velocities = [0.0] * len(self.joint_names)
        _set_duration(point.time_from_start, float(self.cfg["servo_command_horizon_sec"]))
        trajectory.points = [point]
        self.publisher.publish(trajectory)

    def publish(self, joints: np.ndarray, target: np.ndarray) -> tuple[float, float]:
        if not self.active:
            raise RuntimeError("right-arm servo is not enabled")
        joints = np.asarray(joints, dtype=np.float64)
        command = self.policy.compute(joints, target)
        if self.filtered_velocity is None:
            self.filtered_velocity = np.zeros_like(command.joint_velocity)
        smoothing = float(self.cfg["servo_velocity_smoothing"])
        self.filtered_velocity = (
            smoothing * command.joint_velocity
            + (1.0 - smoothing) * self.filtered_velocity
        )
        if self.commanded_joints is None:
            self.commanded_joints = joints.copy()
        update_period = float(self.cfg["servo_update_period_sec"])
        horizon = float(self.cfg["servo_command_horizon_sec"])
        watchdog = float(self.cfg["servo_watchdog_stop_sec"])
        # Integrate from the previous command target. Recomputing from measured
        # joints would reset the target whenever hardware feedback lags.
        first = self.commanded_joints + self.filtered_velocity * update_period
        stop = first + self.filtered_velocity * max(0.0, watchdog - horizon) * 0.5
        margin = float(self.cfg["joint_limit_margin_rad"])
        if not self.kinematics.within_limits(first, margin) or not self.kinematics.within_limits(stop, margin):
            raise RuntimeError("right-arm servo target approaches a joint limit")
        if float(np.max(np.abs(first - joints))) > float(self.cfg["joint_delta_limit_rad"]):
            raise RuntimeError("right-arm servo joint step exceeds configured limit")

        trajectory = JointTrajectory()
        trajectory.joint_names = self.joint_names
        move = JointTrajectoryPoint()
        move.positions = first.tolist()
        move.velocities = self.filtered_velocity.tolist()
        _set_duration(move.time_from_start, horizon)
        stop_point = JointTrajectoryPoint()
        stop_point.positions = stop.tolist()
        stop_point.velocities = [0.0] * len(self.joint_names)
        _set_duration(stop_point.time_from_start, watchdog)
        trajectory.points = [move, stop_point]
        self.publisher.publish(trajectory)
        self.commanded_joints = first.copy()
        return command.position_error_norm, float(np.max(np.abs(command.joint_velocity)))

    def disable(self, joints: np.ndarray | None) -> None:
        if not self.active:
            return
        fresh_state = (
            self.node.right is not None
            and time.monotonic() - self.node.right.received_monotonic
            <= float(self.cfg["state_timeout_sec"])
        )
        if joints is not None and fresh_state:
            self._publish_hold(joints)
        time.sleep(float(self.cfg["servo_watchdog_stop_sec"]) + 0.05)
        self.active = False
        self.active_controller = None
        self.commanded_joints = None
        self.filtered_velocity = None
