from __future__ import annotations

import numpy as np
from scipy.spatial.transform import Rotation


class PoseMapper:
    """Map leader-relative pose to a follower target.

    The leader is an input device.  Each target is computed from the current
    leader pose relative to the most recent reference, so stopping the leader
    stops the follower target instead of integrating drift.
    """

    def __init__(
        self,
        mapping_matrix: np.ndarray,
        translation_scales: dict[str, float],
        translation_deadband_m: float,
        rotation_scales: dict[str, float] | None = None,
        rotation_deadband_rad: float = 0.0,
        orientation_enabled: bool = False,
        orientation_axis_signs: tuple[float, float, float] = (1.0, 1.0, 1.0),
        orientation_axes: tuple[bool, bool, bool] = (True, True, True),
    ) -> None:
        matrix = np.asarray(mapping_matrix, dtype=np.float64)
        if matrix.shape != (3, 3) or not np.all(np.isfinite(matrix)):
            raise ValueError("mapping_matrix must be a finite 3x3 matrix")
        if any(not np.isfinite(v) or v <= 0.0 for v in translation_scales.values()):
            raise ValueError("translation scales must be finite and positive")
        if rotation_scales is None:
            rotation_scales = dict(translation_scales)
        if any(not np.isfinite(v) or v <= 0.0 for v in rotation_scales.values()):
            raise ValueError("rotation scales must be finite and positive")
        if translation_deadband_m < 0.0:
            raise ValueError("translation deadband must be non-negative")
        if rotation_deadband_rad < 0.0:
            raise ValueError("rotation deadband must be non-negative")
        signs = np.asarray(orientation_axis_signs, dtype=np.float64)
        axes = np.asarray(orientation_axes, dtype=bool)
        if signs.shape != (3,) or not np.all(np.isfinite(signs)):
            raise ValueError("orientation_axis_signs must contain three finite values")
        if not np.all(np.isin(signs, (-1.0, 1.0))):
            raise ValueError("orientation_axis_signs must contain only -1 or 1")
        if axes.shape != (3,):
            raise ValueError("orientation_axes must contain three values")
        self.mapping_matrix = matrix
        self.translation_scales = dict(translation_scales)
        self.rotation_scales = dict(rotation_scales)
        self.translation_deadband_m = float(translation_deadband_m)
        self.rotation_deadband_rad = float(rotation_deadband_rad)
        self.orientation_enabled = bool(orientation_enabled)
        self.orientation_axis_signs = signs
        self.orientation_axes = axes
        self.mode = "normal"
        self.leader_reference: np.ndarray | None = None
        self.follower_reference: np.ndarray | None = None

    @property
    def initialized(self) -> bool:
        return self.leader_reference is not None and self.follower_reference is not None

    def begin(self, leader_pose: np.ndarray, follower_target: np.ndarray) -> None:
        self._set_reference(leader_pose, follower_target)
        self.mode = "normal"

    def _set_reference(self, leader_pose: np.ndarray, follower_target: np.ndarray) -> None:
        leader = np.asarray(leader_pose, dtype=np.float64)
        follower = np.asarray(follower_target, dtype=np.float64)
        if leader.shape != (4, 4) or follower.shape != (4, 4):
            raise ValueError("reference poses must be 4x4")
        if not np.all(np.isfinite(leader)) or not np.all(np.isfinite(follower)):
            raise ValueError("reference poses must be finite")
        self.leader_reference = leader.copy()
        self.follower_reference = follower.copy()

    def target(self, leader_pose: np.ndarray) -> np.ndarray:
        if not self.initialized:
            raise RuntimeError("PoseMapper.begin() must be called before target()")
        leader = np.asarray(leader_pose, dtype=np.float64)
        if leader.shape != (4, 4) or not np.all(np.isfinite(leader)):
            raise ValueError("leader pose must be a finite 4x4 matrix")
        delta = leader[:3, 3] - self.leader_reference[:3, 3]
        mapped = self.mapping_matrix @ delta
        mapped[np.abs(mapped) < self.translation_deadband_m] = 0.0
        target = self.follower_reference.copy()
        target[:3, 3] += self.translation_scales[self.mode] * mapped
        if self.orientation_enabled:
            # Use the leader's local rotation vector.  This makes a wrist
            # roll/pitch/yaw directly control the corresponding follower TCP
            # axis, independent of the two arms' different base orientations.
            leader_delta_r = self.leader_reference[:3, :3].T @ leader[:3, :3]
            rotvec = Rotation.from_matrix(leader_delta_r).as_rotvec()
            rotvec = rotvec * self.orientation_axis_signs
            rotvec[~self.orientation_axes] = 0.0
            angle = float(np.linalg.norm(rotvec))
            if angle < self.rotation_deadband_rad:
                mapped_delta_r = np.eye(3)
            else:
                mapped_delta_r = Rotation.from_rotvec(
                    rotvec * self.rotation_scales[self.mode]
                ).as_matrix()
            target[:3, :3] = self.follower_reference[:3, :3] @ mapped_delta_r
        return target

    def recenter(self, leader_pose: np.ndarray, follower_target: np.ndarray) -> None:
        self._set_reference(leader_pose, follower_target)

    def set_mode(self, mode: str, leader_pose: np.ndarray, current_target: np.ndarray) -> None:
        if mode not in self.translation_scales:
            raise ValueError(f"unknown teleop mode: {mode}")
        # Rebase at the current command so changing gain cannot jump the target.
        self._set_reference(leader_pose, current_target)
        self.mode = mode
