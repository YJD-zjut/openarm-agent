from __future__ import annotations

import time

import numpy as np
from std_msgs.msg import Float64MultiArray

from src.controllers.cartesian_servo import CartesianServoPolicy, ServoConfig
from src.controllers.ros2_control_cli import ensure_controller_loaded, run_control_command, switch_controllers
from src.controllers.serial_chain_kinematics import SerialChainKinematics
from src.teleop.controller_status import find_active_right_controller


class RightArmVelocityController:
    """Continuous right-arm TCP follower backed by forward joint velocities.

    JTC remains responsible for positioning and grasping. This controller is
    only armed during teleoperation, where a fresh short trajectory would
    otherwise continually replace the previous JTC goal.
    """

    velocity_controller = "right_forward_velocity_controller"

    def __init__(self, node, cfg: dict, kinematics: SerialChainKinematics) -> None:
        self.node = node
        self.cfg = cfg
        self.kinematics = kinematics
        self.publisher = node.create_publisher(
            Float64MultiArray, f"/{self.velocity_controller}/commands", 10
        )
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
        self.restore_controller: str | None = None
        self.filtered_velocity = np.zeros(7, dtype=np.float64)
        self.active = False

    def enable(self, joints: np.ndarray, target: np.ndarray) -> None:
        raise RuntimeError(
            "Velocity-only streaming is incompatible with the current OpenArm MIT "
            "position-hold driver. Use RightArmPositionController."
        )

    def publish_zero(self) -> None:
        message = Float64MultiArray()
        message.data = [0.0] * 7
        self.publisher.publish(message)

    def publish(self, joints: np.ndarray, target: np.ndarray) -> tuple[float, float]:
        if not self.active:
            raise RuntimeError("right-arm velocity controller is not enabled")
        command = self.policy.compute(np.asarray(joints, dtype=np.float64), target)
        smoothing = float(self.cfg["servo_velocity_smoothing"])
        self.filtered_velocity = (
            smoothing * command.joint_velocity
            + (1.0 - smoothing) * self.filtered_velocity
        )
        message = Float64MultiArray()
        message.data = self.filtered_velocity.tolist()
        self.publisher.publish(message)
        return command.position_error_norm, float(np.max(np.abs(self.filtered_velocity)))

    def disable(self, joints: np.ndarray | None = None) -> None:
        if not self.active:
            return
        for _ in range(4):
            self.publish_zero()
            time.sleep(0.02)
        restore = self.restore_controller
        self.active = False
        self.restore_controller = None
        self.filtered_velocity.fill(0.0)
        if restore is not None:
            switch_controllers(self.velocity_controller, restore)
