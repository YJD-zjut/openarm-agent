from __future__ import annotations

import numpy as np
from scipy.optimize import lsq_linear
from scipy.spatial.transform import Rotation

from .cartesian_servo import CartesianServoPolicy, ServoCommand, _clip_norm


class JointLimitedServoPolicy(CartesianServoPolicy):
    """Bound differential IK before integrating a position command.

    A velocity damper slows outward motion within the joint-limit influence
    zone. Bounded least squares can redistribute motion across other joints;
    it does not assume an unreachable Cartesian target becomes reachable.
    """

    def __init__(self, kinematics, config, margin, influence, acceleration, angular_task_weight=1.0):
        super().__init__(kinematics, config)
        self.margin = float(margin)
        self.influence = float(influence)
        self.acceleration = float(acceleration)
        self.angular_task_weight = float(angular_task_weight)
        if (self.margin < 0 or self.influence <= 0 or self.acceleration <= 0
                or not np.isfinite(self.angular_task_weight) or self.angular_task_weight <= 0):
            raise ValueError("invalid joint-limit servo settings")
        self.limiting_joints: list[int] = []

    def compute(self, joint_positions, target_transform, dt=1 / 30, previous_velocity=None, motion_scale=1.0):
        q = np.asarray(joint_positions, dtype=float)
        target = np.asarray(target_transform, dtype=float)
        previous = np.zeros_like(q) if previous_velocity is None else np.asarray(previous_velocity, dtype=float)
        if (q.shape != (7,) or previous.shape != q.shape or target.shape != (4, 4)
                or not np.all(np.isfinite(q)) or not np.all(np.isfinite(previous))
                or not np.all(np.isfinite(target)) or not np.isfinite(dt) or dt <= 0):
            raise RuntimeError("invalid bounded-servo input")
        lower = self.kinematics.lower_bounds + self.margin
        upper = self.kinematics.upper_bounds - self.margin
        hard_lower = self.kinematics.lower_bounds
        hard_upper = self.kinematics.upper_bounds
        outside = np.flatnonzero((q < hard_lower - 1e-10) | (q > hard_upper + 1e-10))
        if len(outside):
            detail = "; ".join(f"J{i+1}={q[i]:.5f}, allowed=[{hard_lower[i]:.5f},{hard_upper[i]:.5f}]" for i in outside)
            raise RuntimeError(f"right command outside joint limit: {detail}")

        current = self.kinematics.forward(q)
        error_p = target[:3, 3] - current[:3, 3]
        error_r = Rotation.from_matrix(target[:3, :3] @ current[:3, :3].T).as_rotvec()
        linear = _clip_norm(self.config.linear_gain * error_p, self.config.max_linear_speed_mps)
        angular = _clip_norm(self.config.angular_gain * error_r, self.config.max_angular_speed_radps)
        if np.linalg.norm(error_p) <= self.config.position_tolerance_m:
            linear.fill(0)
        if np.linalg.norm(error_r) <= self.config.orientation_tolerance_rad:
            angular.fill(0)
        if not np.isfinite(motion_scale) or not 0 <= motion_scale <= 1:
            raise RuntimeError('invalid servo motion scale')
        twist = np.r_[linear, angular] * motion_scale
        jacobian = self.kinematics.numerical_jacobian(q)
        singular_values = np.linalg.svd(jacobian, compute_uv=False)

        # Startup can be inside the soft margin but still inside URDF limits.
        # Zero outward speed there permits retreat without moving on enable.
        distance_low = np.maximum(q - lower, 0)
        distance_high = np.maximum(upper - q, 0)
        speed = self.config.max_joint_speed_radps
        speed_low = speed * np.minimum(distance_low / self.influence, 1)
        speed_high = speed * np.minimum(distance_high / self.influence, 1)
        lo = np.maximum.reduce([-speed_low, -distance_low / dt, previous - self.acceleration * dt])
        hi = np.minimum.reduce([speed_high, distance_high / dt, previous + self.acceleration * dt])
        if np.any(lo > hi + 1e-10):
            raise RuntimeError("joint braking bounds incompatible; holding position")
        # At a zero-width bound eliminate the fixed variable from the solve.
        fixed = hi - lo <= 1e-10
        velocity = (lo + hi) / 2
        free = ~fixed
        task_weights = np.r_[np.ones(3), np.full(3, self.angular_task_weight)]
        matrix = np.vstack([task_weights[:, None] * jacobian, self.config.damping * np.eye(7)])
        rhs = np.r_[task_weights * twist, np.zeros(7)] - matrix[:, fixed] @ velocity[fixed]
        if np.any(free):
            result = lsq_linear(matrix[:, free], rhs, bounds=(lo[free], hi[free]),
                                method="bvls", tol=1e-8, max_iter=60)
            if not result.success or not np.all(np.isfinite(result.x)):
                raise RuntimeError("bounded differential IK did not converge")
            velocity[free] = result.x
        self.limiting_joints = (np.flatnonzero(
            (distance_low < self.influence) | (distance_high < self.influence)
        ) + 1).tolist()
        return ServoCommand(velocity, error_p, error_r, jacobian @ velocity, singular_values)
