from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy.spatial.transform import Rotation


@dataclass(frozen=True)
class SafetyResult:
    target: np.ndarray
    accepted: bool
    blocked_reason: str | None
    step_limited: bool


class SafetyFilter:
    def __init__(
        self,
        workspace_min: np.ndarray,
        workspace_max: np.ndarray,
        max_translation_step_m: float,
        orientation_enabled: bool = False,
        max_rotation_step_rad: float = 0.0,
    ) -> None:
        self.workspace_min = np.asarray(workspace_min, dtype=np.float64)
        self.workspace_max = np.asarray(workspace_max, dtype=np.float64)
        if self.workspace_min.shape != (3,) or self.workspace_max.shape != (3,):
            raise ValueError("workspace bounds must have three coordinates")
        if np.any(self.workspace_min >= self.workspace_max):
            raise ValueError("workspace_min must be less than workspace_max")
        if max_translation_step_m <= 0.0 or max_rotation_step_rad < 0.0:
            raise ValueError("step limits must be positive/non-negative")
        self.max_translation_step_m = float(max_translation_step_m)
        self.orientation_enabled = bool(orientation_enabled)
        self.max_rotation_step_rad = float(max_rotation_step_rad)

    def apply(self, previous_target: np.ndarray, proposed_target: np.ndarray) -> SafetyResult:
        previous = np.asarray(previous_target, dtype=np.float64)
        proposed = np.asarray(proposed_target, dtype=np.float64)
        if previous.shape != (4, 4) or proposed.shape != (4, 4):
            raise ValueError("target poses must be 4x4")
        p = proposed[:3, 3]
        if np.any(p < self.workspace_min) or np.any(p > self.workspace_max):
            return SafetyResult(previous.copy(), False, "workspace_bounds", False)

        delta = p - previous[:3, 3]
        distance = float(np.linalg.norm(delta))
        limited = distance > self.max_translation_step_m
        result = proposed.copy()
        if limited:
            result[:3, 3] = previous[:3, 3] + delta * (self.max_translation_step_m / distance)
        if not self.orientation_enabled:
            result[:3, :3] = previous[:3, :3]
        else:
            delta_rotation = result[:3, :3] @ previous[:3, :3].T
            rotation_vector = Rotation.from_matrix(delta_rotation).as_rotvec()
            angle = float(np.linalg.norm(rotation_vector))
            if angle > self.max_rotation_step_rad > 0.0:
                result[:3, :3] = Rotation.from_rotvec(
                    rotation_vector * (self.max_rotation_step_rad / angle)
                ).as_matrix() @ previous[:3, :3]
            elif angle > 0.0 and self.max_rotation_step_rad == 0.0:
                result[:3, :3] = previous[:3, :3]
        return SafetyResult(result, True, None, limited)
