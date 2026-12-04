from __future__ import annotations

import numpy as np
from scipy.spatial.transform import Rotation

from .pose_mapper import PoseMapper
from .teleop_safety import SafetyFilter, SafetyResult


class TeleopController:
    """Own the command target; measured follower pose is feedback, never the mapping origin."""

    def __init__(self, mapper: PoseMapper, safety: SafetyFilter, smoothing_alpha: float = 1.0) -> None:
        if not 0.0 < smoothing_alpha <= 1.0:
            raise ValueError("smoothing_alpha must be in (0, 1]")
        self.mapper = mapper
        self.safety = safety
        self.smoothing_alpha = smoothing_alpha
        self.orientation_only = False
        self.right_target_pose: np.ndarray | None = None
        self.previous_command_pose: np.ndarray | None = None

    def begin(self, leader_pose: np.ndarray, right_actual_pose: np.ndarray) -> None:
        self.right_target_pose = np.asarray(right_actual_pose, dtype=np.float64).copy()
        self.previous_command_pose = self.right_target_pose.copy()
        self.mapper.begin(leader_pose, self.right_target_pose)
        self.orientation_only = False

    def update(self, leader_pose: np.ndarray) -> SafetyResult:
        if self.right_target_pose is None:
            raise RuntimeError("teleop controller has no episode target")
        proposed = self.mapper.target(leader_pose)
        if self.orientation_only:
            proposed[:3, 3] = self.mapper.follower_reference[:3, 3]
        alpha = self.smoothing_alpha
        if alpha < 1.0:
            smoothed = self.right_target_pose.copy()
            smoothed[:3, 3] += alpha * (proposed[:3, 3] - smoothed[:3, 3])
            rotation_delta = proposed[:3, :3] @ smoothed[:3, :3].T
            smoothed[:3, :3] = Rotation.from_rotvec(
                alpha * Rotation.from_matrix(rotation_delta).as_rotvec()
            ).as_matrix() @ smoothed[:3, :3]
            proposed = smoothed
        result = self.safety.apply(self.right_target_pose, proposed)
        if result.accepted:
            self.previous_command_pose = self.right_target_pose.copy()
            self.right_target_pose = result.target.copy()
        return result

    def freeze(self) -> np.ndarray:
        if self.right_target_pose is None:
            raise RuntimeError("teleop controller has no episode target")
        return self.right_target_pose.copy()

    def recenter(self, leader_pose: np.ndarray) -> None:
        if self.right_target_pose is None:
            raise RuntimeError("teleop controller has no episode target")
        self.mapper.recenter(leader_pose, self.right_target_pose)

    def resume_at_actual(self, leader_pose: np.ndarray, right_actual_pose: np.ndarray) -> None:
        """Discard pending motion after a physical hold without changing scale."""
        self.right_target_pose = np.asarray(right_actual_pose, dtype=np.float64).copy()
        self.previous_command_pose = self.right_target_pose.copy()
        self.mapper.recenter(leader_pose, self.right_target_pose)

    def set_mode(self, mode: str, leader_pose: np.ndarray) -> None:
        if self.right_target_pose is None:
            raise RuntimeError("teleop controller has no episode target")
        self.mapper.set_mode(mode, leader_pose, self.right_target_pose)

    def toggle_orientation_only(self, leader_pose: np.ndarray) -> bool:
        if self.right_target_pose is None or not self.mapper.orientation_enabled:
            raise RuntimeError("orientation control is not available")
        self.mapper.recenter(leader_pose, self.right_target_pose)
        self.orientation_only = not self.orientation_only
        return self.orientation_only

    def end(self, right_actual_pose: np.ndarray) -> None:
        self.right_target_pose = np.asarray(right_actual_pose, dtype=np.float64).copy()
        self.previous_command_pose = self.right_target_pose.copy()
