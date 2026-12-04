from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy.spatial.transform import Rotation

from .serial_chain_kinematics import SerialChainKinematics


def _clip_norm(vector: np.ndarray, maximum: float) -> np.ndarray:
    norm = float(np.linalg.norm(vector))
    if norm <= maximum or norm < 1e-12:
        return vector
    return vector * (maximum / norm)


@dataclass(frozen=True)
class ServoConfig:
    linear_gain: float = 2.0
    angular_gain: float = 1.5
    max_linear_speed_mps: float = 0.004
    max_angular_speed_radps: float = 0.08
    max_joint_speed_radps: float = 0.05
    damping: float = 0.03
    position_tolerance_m: float = 0.0005
    orientation_tolerance_rad: float = 0.01
    minimum_singular_value: float = 1e-4


@dataclass(frozen=True)
class ServoCommand:
    joint_velocity: np.ndarray
    position_error: np.ndarray
    orientation_error: np.ndarray
    predicted_twist: np.ndarray
    singular_values: np.ndarray

    @property
    def position_error_norm(self) -> float:
        return float(np.linalg.norm(self.position_error))

    @property
    def orientation_error_norm(self) -> float:
        return float(np.linalg.norm(self.orientation_error))


class CartesianServoPolicy:
    def __init__(
        self,
        kinematics: SerialChainKinematics,
        config: ServoConfig,
    ) -> None:
        self.kinematics = kinematics
        self.config = config

    def compute(
        self,
        joint_positions: np.ndarray,
        target_transform: np.ndarray,
    ) -> ServoCommand:
        positions = np.asarray(joint_positions, dtype=np.float64)
        target = np.asarray(target_transform, dtype=np.float64)
        current = self.kinematics.forward(positions)
        position_error = target[:3, 3] - current[:3, 3]
        orientation_error = Rotation.from_matrix(
            target[:3, :3] @ current[:3, :3].T
        ).as_rotvec()

        linear_velocity = _clip_norm(
            self.config.linear_gain * position_error,
            self.config.max_linear_speed_mps,
        )
        angular_velocity = _clip_norm(
            self.config.angular_gain * orientation_error,
            self.config.max_angular_speed_radps,
        )
        desired_twist = np.concatenate([linear_velocity, angular_velocity])

        jacobian = self.kinematics.numerical_jacobian(positions)
        singular_values = np.linalg.svd(jacobian, compute_uv=False)
        if float(singular_values[-1]) < self.config.minimum_singular_value:
            raise RuntimeError(
                "Cartesian servo refused near singularity: "
                f"minimum singular value={float(singular_values[-1]):.6g}"
            )

        damping_squared = self.config.damping * self.config.damping
        joint_velocity = jacobian.T @ np.linalg.solve(
            jacobian @ jacobian.T + damping_squared * np.eye(6),
            desired_twist,
        )
        max_joint_velocity = float(np.max(np.abs(joint_velocity)))
        if max_joint_velocity > self.config.max_joint_speed_radps:
            joint_velocity *= self.config.max_joint_speed_radps / max_joint_velocity

        return ServoCommand(
            joint_velocity=joint_velocity,
            position_error=position_error,
            orientation_error=orientation_error,
            predicted_twist=jacobian @ joint_velocity,
            singular_values=singular_values,
        )

    def converged(self, command: ServoCommand) -> bool:
        return (
            command.position_error_norm <= self.config.position_tolerance_m
            and command.orientation_error_norm <= self.config.orientation_tolerance_rad
        )
