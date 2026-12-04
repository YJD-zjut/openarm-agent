from __future__ import annotations

import math
import contextlib
import io
from pathlib import Path
from typing import Any

import numpy as np
from scipy.spatial.transform import Rotation
from urdf_parser_py.urdf import URDF


def _xyz_rpy_transform(xyz: list[float], rpy: list[float]) -> np.ndarray:
    transform = np.eye(4, dtype=np.float64)
    transform[:3, :3] = Rotation.from_euler("xyz", rpy).as_matrix()
    transform[:3, 3] = np.asarray(xyz, dtype=np.float64)
    return transform


def _axis_angle_transform(axis: list[float], angle: float) -> np.ndarray:
    axis_vector = np.asarray(axis, dtype=np.float64)
    norm = float(np.linalg.norm(axis_vector))
    transform = np.eye(4, dtype=np.float64)
    if norm > 1e-12:
        transform[:3, :3] = Rotation.from_rotvec(axis_vector / norm * angle).as_matrix()
    return transform


def _axis_translation_transform(axis: list[float], distance: float) -> np.ndarray:
    axis_vector = np.asarray(axis, dtype=np.float64)
    norm = float(np.linalg.norm(axis_vector))
    transform = np.eye(4, dtype=np.float64)
    if norm > 1e-12:
        transform[:3, 3] = axis_vector / norm * distance
    return transform


class SerialChainKinematics:
    def __init__(
        self,
        robot: URDF,
        joint_names: list[str],
        base_link: str,
        tip_link: str,
    ) -> None:
        self.robot = robot
        self.joint_names = list(joint_names)
        self.base_link = base_link
        self.tip_link = tip_link
        self.chain = self._build_chain()
        self.lower_bounds, self.upper_bounds = self._joint_bounds()

    @classmethod
    def from_urdf_file(
        cls,
        urdf_path: str | Path,
        arm_side: str,
        base_link: str = "openarm_body_link0",
        tip_link: str | None = None,
    ) -> "SerialChainKinematics":
        if arm_side not in {"left", "right"}:
            raise ValueError(f"Unsupported arm side: {arm_side}")
        path = Path(urdf_path)
        # urdf_parser_py predates named visual/collision elements and ros2_control
        # tags. They are irrelevant to kinematics, so silence only those parser
        # compatibility warnings while retaining raised parse errors.
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(
            io.StringIO()
        ):
            robot = URDF.from_xml_string(path.read_bytes())
        prefix = f"openarm_{arm_side}_"
        joint_names = [f"{prefix}joint{index}" for index in range(1, 8)]
        return cls(
            robot=robot,
            joint_names=joint_names,
            base_link=base_link,
            tip_link=tip_link or f"openarm_{arm_side}_hand_tcp",
        )

    def _build_chain(self) -> list[Any]:
        child_to_joint = {joint.child: joint for joint in self.robot.joints}
        chain: list[Any] = []
        current_link = self.tip_link
        visited: set[str] = set()
        while current_link != self.base_link:
            if current_link in visited:
                raise RuntimeError(f"Cycle while building chain to {self.tip_link}")
            visited.add(current_link)
            joint = child_to_joint.get(current_link)
            if joint is None:
                raise RuntimeError(
                    f"Cannot connect {self.base_link} to {self.tip_link}; missing parent of {current_link}"
                )
            chain.append(joint)
            current_link = joint.parent
        chain.reverse()
        chain_joint_names = [joint.name for joint in chain if joint.name in self.joint_names]
        if chain_joint_names != self.joint_names:
            raise RuntimeError(
                f"Unexpected chain joints {chain_joint_names}; expected {self.joint_names}"
            )
        return chain

    def _joint_bounds(self) -> tuple[np.ndarray, np.ndarray]:
        by_name = {joint.name: joint for joint in self.chain}
        lower: list[float] = []
        upper: list[float] = []
        for name in self.joint_names:
            joint = by_name[name]
            if joint.limit is not None and joint.joint_type != "continuous":
                lower.append(float(joint.limit.lower))
                upper.append(float(joint.limit.upper))
            else:
                lower.append(-math.pi)
                upper.append(math.pi)
        return np.asarray(lower, dtype=np.float64), np.asarray(upper, dtype=np.float64)

    def forward(self, joint_positions: np.ndarray) -> np.ndarray:
        positions = np.asarray(joint_positions, dtype=np.float64)
        if positions.shape != (len(self.joint_names),):
            raise ValueError(
                f"Expected {len(self.joint_names)} joint positions, got {positions.shape}"
            )
        values = dict(zip(self.joint_names, positions))
        transform = np.eye(4, dtype=np.float64)
        for joint in self.chain:
            xyz = (
                list(joint.origin.xyz)
                if joint.origin is not None and joint.origin.xyz is not None
                else [0.0, 0.0, 0.0]
            )
            rpy = (
                list(joint.origin.rpy)
                if joint.origin is not None and joint.origin.rpy is not None
                else [0.0, 0.0, 0.0]
            )
            transform = transform @ _xyz_rpy_transform(xyz, rpy)
            if joint.joint_type in {"revolute", "continuous"}:
                transform = transform @ _axis_angle_transform(
                    list(joint.axis) if joint.axis is not None else [0.0, 0.0, 1.0],
                    float(values.get(joint.name, 0.0)),
                )
            elif joint.joint_type == "prismatic":
                transform = transform @ _axis_translation_transform(
                    list(joint.axis) if joint.axis is not None else [0.0, 0.0, 1.0],
                    float(values.get(joint.name, 0.0)),
                )
        return transform

    def numerical_jacobian(
        self,
        joint_positions: np.ndarray,
        epsilon: float = 1e-6,
    ) -> np.ndarray:
        positions = np.asarray(joint_positions, dtype=np.float64)
        base_transform = self.forward(positions)
        base_rotation = base_transform[:3, :3]
        jacobian = np.zeros((6, len(self.joint_names)), dtype=np.float64)
        for index in range(len(self.joint_names)):
            perturbed = positions.copy()
            perturbed[index] += epsilon
            transform = self.forward(perturbed)
            jacobian[:3, index] = (
                transform[:3, 3] - base_transform[:3, 3]
            ) / epsilon
            rotation_delta = transform[:3, :3] @ base_rotation.T
            jacobian[3:, index] = Rotation.from_matrix(rotation_delta).as_rotvec() / epsilon
        return jacobian

    def within_limits(self, joint_positions: np.ndarray, margin: float = 0.0) -> bool:
        positions = np.asarray(joint_positions, dtype=np.float64)
        return bool(
            np.all(positions >= self.lower_bounds + margin)
            and np.all(positions <= self.upper_bounds - margin)
        )
