from __future__ import annotations

import time

import numpy as np
from std_msgs.msg import Float64MultiArray

from src.controllers.cartesian_servo import ServoConfig
from src.controllers.joint_limited_servo import JointLimitedServoPolicy
from src.controllers.ros2_control_cli import ensure_controller_loaded, run_control_command, switch_controllers
from src.teleop.controller_status import find_active_right_controller
from src.teleop.can_link_guard import CanLinkGuard


class RightArmPositionController:
    """Integrate bounded differential IK into persistent MIT position targets.

    OpenArm's velocity interface is feedforward alongside a position spring,
    not an independent velocity mode. Position streaming matches that driver;
    a stopped publisher leaves a bounded position hold, not a latched velocity.
    """

    def __init__(self, node, cfg, kinematics):
        self.node, self.cfg, self.kinematics = node, cfg, kinematics
        self.link_guard = CanLinkGuard(cfg['can_interfaces'])
        self.name = cfg["teleop_controller"]
        if self.name != "right_forward_position_controller":
            raise ValueError("This MIT driver requires right_forward_position_controller")
        self.publisher = node.create_publisher(Float64MultiArray, f"/{self.name}/commands", 1)
        self.policy = JointLimitedServoPolicy(kinematics, ServoConfig(
            linear_gain=float(cfg["servo_linear_gain"]),
            angular_gain=float(cfg["servo_angular_gain"]),
            max_linear_speed_mps=float(cfg["servo_max_linear_speed_mps"]),
            max_angular_speed_radps=float(cfg["servo_max_angular_speed_radps"]),
            max_joint_speed_radps=float(cfg["servo_max_joint_speed_radps"]),
            damping=float(cfg["servo_damping"]),
            position_tolerance_m=float(cfg["servo_position_tolerance_m"]),
            orientation_tolerance_rad=float(cfg["servo_orientation_tolerance_rad"]),
            minimum_singular_value=float(cfg["servo_minimum_singular_value"]),
        ), margin=float(cfg["joint_limit_margin_rad"]),
            influence=float(cfg["servo_joint_limit_influence_rad"]),
            acceleration=float(cfg["servo_max_joint_acceleration_radps2"]),
            angular_task_weight=float(cfg.get("servo_angular_task_weight", 1.0)))
        self.active = False
        self.restore_controller = None
        self.commanded_joints = None
        self.filtered_velocity = np.zeros(7)
        self.last_update = None
        if not 0 < float(cfg['servo_lead_slowdown_fraction']) < 1:
            raise ValueError('servo_lead_slowdown_fraction must be between zero and one')
        self.speed_scale = 1.0
        self.waiting_for_feedback = False
        self.progress_pose = None
        self.progress_joints = None
        self.progress_time = None

    @staticmethod
    def _joints(joints):
        value = np.asarray(joints, dtype=float)
        if value.shape != (7,) or not np.all(np.isfinite(value)):
            raise RuntimeError("right joint feedback must contain seven finite positions")
        return value

    def _fresh_joints(self):
        state = self.node.right
        if state is None or time.monotonic() - state.received_monotonic > float(self.cfg["state_timeout_sec"]):
            raise RuntimeError("right joint feedback is stale")
        return self._joints(state.joint_positions)

    def _send(self, joints):
        message = Float64MultiArray()
        message.data = self._joints(joints).tolist()
        self.publisher.publish(message)

    def enable(self, joints, target):
        if self.active:
            return
        self.link_guard.check()
        self._fresh_joints()
        self.policy.compute(self._joints(joints), target)
        current = find_active_right_controller(run_control_command(["list_controllers"]))
        if current not in ("right_joint_trajectory_controller", "right_cartesian_servo_controller"):
            raise RuntimeError(f"expected positioning JTC before teleop, found {current}")
        ensure_controller_loaded(self.name)
        self.link_guard.check()
        self._fresh_joints()
        self.restore_controller = current
        # Mark responsibility before switching: even an ambiguous CLI failure
        # must leave disable() able to inspect and restore the controller.
        self.active = True
        try:
            switch_controllers(current, self.name)
            if find_active_right_controller(run_control_command(["list_controllers"])) != self.name:
                raise RuntimeError("position controller activation was not confirmed")
            fresh = self._fresh_joints()
            self.link_guard.check()
            self.commanded_joints = fresh.copy()
            self.filtered_velocity.fill(0.0)
            self._send(fresh)
            self.last_update = time.monotonic()
            self.progress_time = self.last_update
            self.progress_pose = self.kinematics.forward(fresh)
            self.progress_joints = fresh.copy()
            self.speed_scale = 1.0
            self.waiting_for_feedback = False
        except Exception:
            self.disable()
            raise

    def publish(self, joints, target):
        if not self.active or self.commanded_joints is None:
            raise RuntimeError("right position servo is not enabled")
        self.link_guard.check()
        self._fresh_joints()
        actual = self._joints(joints)
        now = time.monotonic()
        elapsed = now - self.last_update
        if elapsed > float(self.cfg["servo_command_timeout_sec"]):
            raise RuntimeError("teleop control loop missed its deadline")
        dt = max(1e-6, min(elapsed, 1.0 / float(self.cfg["control_rate_hz"])))
        # Solve from the last sent target to avoid both measured-state resets
        # and integration windup while the hardware is still catching up.
        actual_pose = self.kinematics.forward(actual)
        if not self.kinematics.within_limits(self.commanded_joints):
            raise RuntimeError('right command outside joint limit')
        sent_pose = self.kinematics.forward(self.commanded_joints)
        lead = float(np.linalg.norm(sent_pose[:3, 3] - actual_pose[:3, 3]))
        joint_lead = float(np.max(np.abs(self.commanded_joints - actual)))
        tcp_limit = float(self.cfg['servo_max_command_lead_m'])
        joint_limit = float(self.cfg['joint_delta_limit_rad'])
        hard_tcp_limit = float(self.cfg.get('servo_hard_deviation_m', max(0.20, tcp_limit * 3.0)))
        hard_joint_limit = float(self.cfg.get('servo_hard_joint_deviation_rad', max(0.45, joint_limit * 3.0)))
        if lead > hard_tcp_limit or joint_lead > hard_joint_limit:
            raise RuntimeError('actual right arm deviated beyond hard tracking bounds')
        soft = float(self.cfg['servo_lead_slowdown_fraction'])
        ratio = max(lead / tcp_limit, joint_lead / joint_limit)
        self.speed_scale = float(np.clip((1.0 - ratio) / (1.0 - soft), 0, 1))
        if (np.linalg.norm(actual_pose[:3, 3] - self.progress_pose[:3, 3]) >= .0005
                or np.max(np.abs(actual - self.progress_joints)) >= .002
                or ratio < soft):
            self.progress_time = now
            self.progress_pose = actual_pose.copy()
            self.progress_joints = actual.copy()
        if now - self.progress_time > float(self.cfg['servo_feedback_stall_timeout_sec']):
            raise RuntimeError('right arm stalled while command remained ahead of feedback')
        if ratio >= 1.0:
            self.waiting_for_feedback = True
            self._send(self.commanded_joints)
            self.filtered_velocity.fill(0.0)
            self.last_update = now
            error = np.linalg.norm(actual_pose[:3, 3] - target[:3, 3])
            return float(error), 0.0
        command = self.policy.compute(self.commanded_joints, target, dt, self.filtered_velocity,
                                      motion_scale=self.speed_scale)
        # Acceleration and limit braking are constraints of the same solve.
        # Post-filtering its output could violate a joint's braking bound.
        velocity = command.joint_velocity
        candidate = self.commanded_joints + velocity * dt
        margin = float(self.cfg["joint_limit_margin_rad"])
        lower = np.minimum(self.commanded_joints, self.kinematics.lower_bounds + margin)
        upper = np.maximum(self.commanded_joints, self.kinematics.upper_bounds - margin)
        if (not self.kinematics.within_limits(candidate)
                or np.any(candidate < lower - 1e-10)
                or np.any(candidate > upper + 1e-10)):
            raise RuntimeError("right command approaches a joint limit")
        self.waiting_for_feedback = (
            np.max(np.abs(candidate - actual)) > joint_limit
            or np.linalg.norm(self.kinematics.forward(candidate)[:3, 3] - actual_pose[:3, 3]) > tcp_limit
        )
        if self.waiting_for_feedback:
            # Keep the last bounded command, rather than cancelling teleop or
            # accumulating unsent joint targets. Resume on fresh progress.
            candidate = self.commanded_joints.copy()
            velocity = np.zeros(7)
        self._send(candidate)
        self.commanded_joints = candidate
        self.filtered_velocity = velocity
        self.last_update = now
        error = np.linalg.norm(self.kinematics.forward(actual)[:3, 3] - target[:3, 3])
        return float(error), float(np.max(np.abs(velocity)))

    def command_pose(self):
        if self.commanded_joints is None:
            raise RuntimeError('no right joint command has been sent')
        return self.kinematics.forward(self.commanded_joints)

    def disable(self, joints=None):
        if not self.active:
            return
        current = find_active_right_controller(run_control_command(["list_controllers"]))
        if current == self.name:
            try:
                self._send(self._fresh_joints())
            except RuntimeError:
                # The last bounded position remains a hold if feedback is lost.
                pass
            switch_controllers(self.name, self.restore_controller)
            current = find_active_right_controller(run_control_command(["list_controllers"]))
        if current != self.restore_controller:
            raise RuntimeError("could not confirm restoration of the right positioning controller")
        self.active = False
        self.restore_controller = None
        self.commanded_joints = None
        self.filtered_velocity.fill(0.0)
