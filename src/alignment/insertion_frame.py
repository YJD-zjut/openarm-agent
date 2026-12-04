from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class InsertionFrame:
    insert_axis_base: list[float]
    lateral_axis_1_base: list[float]
    lateral_axis_2_base: list[float]

    def as_dict(self) -> dict:
        return {
            "insert_axis_base": self.insert_axis_base,
            "lateral_axis_1_base": self.lateral_axis_1_base,
            "lateral_axis_2_base": self.lateral_axis_2_base,
        }


def _normalize(vector: np.ndarray) -> np.ndarray:
    norm = float(np.linalg.norm(vector))
    if norm < 1e-9:
        raise ValueError("Cannot normalize near-zero vector")
    return vector / norm


def build_insertion_frame(pre_insert_xyz: list[float], insert_xyz: list[float]) -> InsertionFrame:
    pre = np.asarray(pre_insert_xyz, dtype=np.float64)
    ins = np.asarray(insert_xyz, dtype=np.float64)
    insert_axis = _normalize(ins - pre)
    base_z = np.asarray([0.0, 0.0, 1.0], dtype=np.float64)
    base_x = np.asarray([1.0, 0.0, 0.0], dtype=np.float64)
    reference = base_x if abs(float(np.dot(insert_axis, base_z))) > 0.92 else base_z
    lateral_1 = reference - float(np.dot(reference, insert_axis)) * insert_axis
    lateral_1 = _normalize(lateral_1)
    lateral_2 = _normalize(np.cross(insert_axis, lateral_1))
    return InsertionFrame(
        insert_axis_base=[float(v) for v in insert_axis],
        lateral_axis_1_base=[float(v) for v in lateral_1],
        lateral_axis_2_base=[float(v) for v in lateral_2],
    )


def compose_offset(frame: InsertionFrame, lateral_1_m: float = 0.0, lateral_2_m: float = 0.0, insert_m: float = 0.0) -> list[float]:
    vec = (
        np.asarray(frame.lateral_axis_1_base, dtype=np.float64) * float(lateral_1_m)
        + np.asarray(frame.lateral_axis_2_base, dtype=np.float64) * float(lateral_2_m)
        + np.asarray(frame.insert_axis_base, dtype=np.float64) * float(insert_m)
    )
    return [float(v) for v in vec]
