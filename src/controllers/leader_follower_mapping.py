from __future__ import annotations

import numpy as np
from scipy.spatial.transform import Rotation


def mirror_tcp_delta(
    leader_start: np.ndarray,
    leader_current: np.ndarray,
    follower_start: np.ndarray,
    reflection: np.ndarray | None = None,
) -> np.ndarray:
    """Map a leader's spatial TCP delta through a sagittal/task-frame reflection."""
    leader_start = np.asarray(leader_start, dtype=np.float64)
    leader_current = np.asarray(leader_current, dtype=np.float64)
    follower_start = np.asarray(follower_start, dtype=np.float64)
    mirror = np.diag([1.0, -1.0, 1.0]) if reflection is None else np.asarray(reflection, dtype=np.float64)
    if any(transform.shape != (4, 4) for transform in (leader_start, leader_current, follower_start)):
        raise ValueError("TCP transforms must be 4x4")
    if mirror.shape != (3, 3) or not np.allclose(mirror.T @ mirror, np.eye(3), atol=1e-7):
        raise ValueError("reflection must be an orthogonal 3x3 matrix")

    delta_position = leader_current[:3, 3] - leader_start[:3, 3]
    delta_rotation = leader_current[:3, :3] @ leader_start[:3, :3].T
    mapped = np.eye(4, dtype=np.float64)
    mapped[:3, 3] = mirror @ delta_position
    mapped[:3, :3] = mirror @ delta_rotation @ mirror.T
    if not np.isclose(np.linalg.det(mapped[:3, :3]), 1.0, atol=1e-6):
        raise ValueError("mapped rotation is not a proper rotation")

    target = np.eye(4, dtype=np.float64)
    target[:3, 3] = follower_start[:3, 3] + mapped[:3, 3]
    target[:3, :3] = mapped[:3, :3] @ follower_start[:3, :3]
    return target


def tcp_delta(previous: np.ndarray, current: np.ndarray) -> list[float]:
    """Return measured spatial TCP displacement [xyz m, rotvec rad]."""
    previous = np.asarray(previous, dtype=np.float64)
    current = np.asarray(current, dtype=np.float64)
    translation = current[:3, 3] - previous[:3, 3]
    rotation = current[:3, :3] @ previous[:3, :3].T
    return np.concatenate([translation, Rotation.from_matrix(rotation).as_rotvec()]).tolist()


class LeaderFollowerMapper:
    """Map leader motion since the last follower observation into follower base frame."""

    def __init__(self, reflection: np.ndarray | None = None) -> None:
        self.reflection = (
            np.diag([1.0, -1.0, 1.0])
            if reflection is None
            else np.asarray(reflection, dtype=np.float64)
        )
        if self.reflection.shape != (3, 3):
            raise ValueError("reflection must be 3x3")
        if not np.allclose(self.reflection.T @ self.reflection, np.eye(3), atol=1e-7):
            raise ValueError("reflection must be orthogonal")
        self._leader_anchor: np.ndarray | None = None
        self._follower_anchor: np.ndarray | None = None

    @property
    def calibrated(self) -> bool:
        return self._leader_anchor is not None and self._follower_anchor is not None

    def reset(self, leader_pose: np.ndarray, follower_pose: np.ndarray) -> None:
        leader = np.asarray(leader_pose, dtype=np.float64)
        follower = np.asarray(follower_pose, dtype=np.float64)
        if leader.shape != (4, 4) or follower.shape != (4, 4):
            raise ValueError("TCP transforms must be 4x4")
        self._leader_anchor = leader.copy()
        self._follower_anchor = follower.copy()

    def target(self, leader_pose: np.ndarray, follower_pose: np.ndarray) -> np.ndarray:
        if not self.calibrated:
            raise RuntimeError("Call reset() before requesting mapped targets")
        leader = np.asarray(leader_pose, dtype=np.float64)
        follower = np.asarray(follower_pose, dtype=np.float64)
        if leader.shape != (4, 4) or follower.shape != (4, 4):
            raise ValueError("TCP transforms must be 4x4")
        del follower  # Current follower pose is sampled independently for feedback/logging.
        return mirror_tcp_delta(
            self._leader_anchor, leader, self._follower_anchor, self.reflection
        )

    def advance(self, leader_pose: np.ndarray, follower_pose: np.ndarray) -> None:
        """Advance the incremental anchor after the follower has tracked the current target."""
        self.reset(leader_pose, follower_pose)


def validate_mapped_target(
    target: np.ndarray,
    anchor: np.ndarray,
    *,
    max_translation_m: float,
    max_rotation_rad: float,
    minimum_z_m: float,
) -> None:
    """Reject mapped TCP goals outside the configured conservative workspace envelope."""
    target = np.asarray(target, dtype=np.float64)
    anchor = np.asarray(anchor, dtype=np.float64)
    if target.shape != (4, 4) or anchor.shape != (4, 4):
        raise ValueError("TCP transforms must be 4x4")
    if not np.all(np.isfinite(target)) or not np.all(np.isfinite(anchor)):
        raise ValueError("TCP transforms must contain only finite values")
    translation = float(np.linalg.norm(target[:3, 3] - anchor[:3, 3]))
    rotation = Rotation.from_matrix(target[:3, :3] @ anchor[:3, :3].T).magnitude()
    if translation > max_translation_m:
        raise ValueError("Mapped target exceeds translation envelope")
    if rotation > max_rotation_rad:
        raise ValueError("Mapped target exceeds rotation envelope")
    if float(target[2, 3]) < minimum_z_m:
        raise ValueError("Mapped target is below the configured TCP height floor")
