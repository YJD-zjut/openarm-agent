"""Geometric arrival checks independent of a controller's success status."""

import numpy as np
from scipy.spatial.transform import Rotation


class StableArrival:
    def __init__(self, duration_sec=3.0):
        if not np.isfinite(duration_sec) or duration_sec <= 0:
            raise ValueError("Stable arrival duration must be finite and positive")
        self.duration_sec = duration_sec
        self.started_at = None
        self.last_time = None

    def update(self, passed, now, feedback_fresh=True):
        if not np.isfinite(now) or (self.last_time is not None and now < self.last_time):
            raise ValueError("Arrival time must be finite and monotonic")
        self.last_time = now
        if not passed or not feedback_fresh:
            self.started_at = None
            return False
        if self.started_at is None:
            self.started_at = now
        return now - self.started_at >= self.duration_sec


def validate_goal_margin_path(joint_names, points, bounds):
    if not bounds:
        return
    for name, limits in bounds.items():
        if name not in joint_names or len(limits) != 2:
            raise ValueError("Invalid joint goal bounds")
        low, high = limits
        if not np.isfinite([low, high]).all() or low >= high:
            raise ValueError("Invalid joint goal interval")
        index = joint_names.index(name)
        start = points[0]["positions_rad"][index]
        endpoint = points[-1]["positions_rad"][index]
        if not low - 1e-6 <= endpoint <= high + 1e-6:
            raise ValueError(f"{name}: endpoint violates joint margin")
        # An initial near-limit state may escape, but must not move farther out.
        if any(not min(low, start) - 1e-6 <= p["positions_rad"][index] <= max(high, start) + 1e-6
               for p in points):
            raise ValueError(f"{name}: path moves farther toward joint limit")


def assess_arrival(kinematics, planned_joints, actual_joints, requested_xyz,
                   position_tolerance_m=0.003, rotation_tolerance_deg=2.0):
    limits = np.asarray([position_tolerance_m, rotation_tolerance_deg])
    if not np.isfinite(limits).all() or np.any(limits <= 0):
        raise ValueError("Arrival tolerances must be finite and positive")
    joints = np.asarray([planned_joints, actual_joints], dtype=float)
    xyz = np.asarray(requested_xyz, dtype=float)
    if joints.shape != (2, 7) or xyz.shape != (3,) or not np.isfinite(joints).all() or not np.isfinite(xyz).all():
        raise ValueError("Invalid arrival state")
    planned, actual = [kinematics.forward(q) for q in joints]
    planning_error = float(np.linalg.norm(planned[:3, 3] - xyz))
    tracking_error = float(np.linalg.norm(actual[:3, 3] - planned[:3, 3]))
    requested_error = float(np.linalg.norm(actual[:3, 3] - xyz))
    rotation_error = float(np.degrees(Rotation.from_matrix(
        planned[:3, :3].T @ actual[:3, :3]).magnitude()))
    return {
        "passed": bool(max(planning_error, tracking_error, requested_error) <= position_tolerance_m
                       and rotation_error <= rotation_tolerance_deg),
        "planning_error_m": planning_error,
        "tracking_error_m": tracking_error,
        "requested_error_m": requested_error,
        "tracking_rotation_error_deg": rotation_error,
    }
