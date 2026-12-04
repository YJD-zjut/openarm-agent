from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence

import numpy as np

from src.controllers.serial_chain_kinematics import SerialChainKinematics


@dataclass(frozen=True)
class ArmSnapshot:
    tcp_pose: np.ndarray
    joint_positions: np.ndarray
    joint_velocities: np.ndarray | None
    received_monotonic: float


def snapshot_from_joint_state(
    names: Sequence[str],
    positions: Sequence[float],
    velocities: Sequence[float],
    received_monotonic: float,
    side: str,
    kinematics: SerialChainKinematics,
) -> ArmSnapshot | None:
    if side not in {"left", "right"}:
        raise ValueError("side must be left or right")
    by_name = {name: index for index, name in enumerate(names)}
    arm_names = [f"openarm_{side}_joint{i}" for i in range(1, 8)]
    if any(name not in by_name or by_name[name] >= len(positions) for name in arm_names):
        return None
    q = np.asarray([positions[by_name[name]] for name in arm_names], dtype=np.float64)
    qd = None
    if all(name in by_name and by_name[name] < len(velocities) for name in arm_names):
        qd = np.asarray([velocities[by_name[name]] for name in arm_names], dtype=np.float64)
    return ArmSnapshot(kinematics.forward(q), q, qd, float(received_monotonic))
