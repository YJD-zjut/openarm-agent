"""Offline candidate for bounded actual-feedback correction; no actuator I/O."""

import numpy as np
from scipy.spatial.transform import Rotation

from alignment.probe_contract import joints
from alignment.probe_ik import solve_probe_ik


def plan_retained_step(
    kin, actual_rad, reference_rad, anchor_reference_rad, goal_xyz_m,
    fixed_rotation, *, max_cartesian_step_m, max_joint_step_rad,
    max_total_joint_rad, max_reference_error_rad, min_progress_m,
    previous_actual_rad=None, previous_direction_xyz=None,
):
    """Propose one command increment; caller must separately screen and verify it."""
    actual = joints(actual_rad)
    reference = joints(reference_rad)
    anchor = joints(anchor_reference_rad)
    goal = np.asarray(goal_xyz_m, dtype=float)
    rotation = np.asarray(fixed_rotation, dtype=float)
    if goal.shape != (3,) or rotation.shape != (3, 3):
        raise ValueError("Invalid Cartesian target or rotation")
    if not np.isfinite(goal).all() or not np.isfinite(rotation).all():
        raise ValueError("Nonfinite Cartesian input")
    limits = (max_cartesian_step_m, max_joint_step_rad, max_total_joint_rad,
              max_reference_error_rad, min_progress_m)
    if not all(np.isfinite(x) and x > 0 for x in limits):
        raise ValueError("Step, tracking and progress limits must be positive")
    if np.max(np.abs(reference - actual)) > max_reference_error_rad:
        raise RuntimeError("Existing reference tracking error exceeds guard")
    pose = kin.forward(actual)
    orientation_error = Rotation.from_matrix(rotation.T @ pose[:3, :3]).magnitude()
    if orientation_error > np.deg2rad(.5):
        raise RuntimeError("Observed orientation differs from fixed observation pose")
    if (previous_actual_rad is None) != (previous_direction_xyz is None):
        raise ValueError("Previous actual and direction must be supplied together")
    if previous_actual_rad is not None:
        previous = joints(previous_actual_rad)
        direction = np.asarray(previous_direction_xyz, dtype=float)
        if direction.shape != (3,) or not np.isfinite(direction).all():
            raise ValueError("Invalid previous direction")
        norm = np.linalg.norm(direction)
        if norm == 0:
            raise ValueError("Previous direction is zero")
        observed = pose[:3, 3] - kin.forward(previous)[:3, 3]
        if np.dot(observed, direction / norm) < min_progress_m:
            raise RuntimeError("Actual feedback made no forward progress")
    error = goal - pose[:3, 3]
    distance = np.linalg.norm(error)
    if distance <= min_progress_m:
        return {"status": "within_threshold", "execution_allowed": False,
                "reference_command_rad": reference.tolist(),
                "actual_error_xyz_m": error.tolist()}
    desired_step = error * min(1., max_cartesian_step_m / distance)
    solved = solve_probe_ik(kin, actual, pose[:3, 3] + desired_step, rotation)
    delta = solved - actual
    candidate = reference + delta
    if np.max(np.abs(delta)) > max_joint_step_rad:
        raise RuntimeError("Joint command step exceeds limit")
    if np.max(np.abs(candidate - anchor)) > max_total_joint_rad:
        raise RuntimeError("Cumulative command exceeds limit")
    if not kin.within_limits(candidate, .02):
        raise RuntimeError("Candidate command violates joint margin")
    return {"status": "candidate_only", "execution_allowed": False,
            "reference_command_rad": candidate.tolist(),
            "command_delta_rad": delta.tolist(),
            "actual_error_xyz_m": error.tolist(),
            "desired_actual_step_xyz_m": desired_step.tolist(),
            "reference_model_step_xyz_m": (kin.forward(candidate)[:3, 3] -
                                           kin.forward(reference)[:3, 3]).tolist(),
            "limitations": "No collision, timing, support, physical TCP or stop/hold verification"}
