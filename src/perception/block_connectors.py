from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np


@dataclass(frozen=True)
class ConnectorCandidate:
    name: str
    connector_type: str
    face: str
    center_xyz: np.ndarray
    axis_xyz: np.ndarray
    diameter_m: float
    tip_xyz: np.ndarray | None = None
    height_m: float | None = None
    approximate_depth_m: float | None = None

    def to_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "name": self.name,
            "type": self.connector_type,
            "face": self.face,
            "center_xyz": [float(v) for v in self.center_xyz],
            "axis_xyz": [float(v) for v in self.axis_xyz],
            "diameter_m": float(self.diameter_m),
        }
        if self.tip_xyz is not None:
            payload["tip_xyz"] = [float(v) for v in self.tip_xyz]
        if self.height_m is not None:
            payload["height_m"] = float(self.height_m)
        if self.approximate_depth_m is not None:
            payload["approximate_depth_m"] = float(self.approximate_depth_m)
        return payload


def normalize(vec: np.ndarray) -> np.ndarray:
    arr = np.asarray(vec, dtype=np.float64)
    norm = float(np.linalg.norm(arr))
    if norm < 1e-12:
        raise ValueError(f"Cannot normalize near-zero vector: {arr.tolist()}")
    return arr / norm


def transform_point(transform: np.ndarray, point_xyz: list[float] | tuple[float, float, float]) -> np.ndarray:
    point = np.asarray([point_xyz[0], point_xyz[1], point_xyz[2], 1.0], dtype=np.float64)
    return (np.asarray(transform, dtype=np.float64) @ point)[:3]


def transform_axis(transform: np.ndarray, axis_xyz: list[float] | tuple[float, float, float]) -> np.ndarray:
    return normalize(np.asarray(transform, dtype=np.float64)[:3, :3] @ np.asarray(axis_xyz, dtype=np.float64))


def connector_candidates_from_block_pose(
    transform: np.ndarray,
    *,
    half_size_m: float = 0.010,
    peg_diameter_m: float = 0.007,
    peg_height_m: float = 0.004,
    hole_diameter_m: float = 0.007,
    hole_depth_m: float = 0.002,
) -> dict[str, Any]:
    peg_tip_local = [0.0, 0.0, half_size_m + peg_height_m]
    peg_center_local = [0.0, 0.0, half_size_m + peg_height_m * 0.5]
    holes = {
        "-z": ([0.0, 0.0, -half_size_m], [0.0, 0.0, -1.0]),
        "+x": ([half_size_m, 0.0, 0.0], [1.0, 0.0, 0.0]),
        "-x": ([-half_size_m, 0.0, 0.0], [-1.0, 0.0, 0.0]),
        "+y": ([0.0, half_size_m, 0.0], [0.0, 1.0, 0.0]),
        "-y": ([0.0, -half_size_m, 0.0], [0.0, -1.0, 0.0]),
    }
    peg = ConnectorCandidate(
        name="peg_top",
        connector_type="peg",
        face="+z",
        center_xyz=transform_point(transform, peg_center_local),
        tip_xyz=transform_point(transform, peg_tip_local),
        axis_xyz=transform_axis(transform, [0.0, 0.0, 1.0]),
        diameter_m=peg_diameter_m,
        height_m=peg_height_m,
    )
    hole_candidates = [
        ConnectorCandidate(
            name=f"hole_{face}",
            connector_type="hole",
            face=face,
            center_xyz=transform_point(transform, center),
            axis_xyz=transform_axis(transform, axis),
            diameter_m=hole_diameter_m,
            approximate_depth_m=hole_depth_m,
        )
        for face, (center, axis) in holes.items()
    ]
    return {
        "peg": peg.to_dict(),
        "holes": {candidate.face: candidate.to_dict() for candidate in hole_candidates},
        "all": [peg.to_dict(), *[candidate.to_dict() for candidate in hole_candidates]],
    }


def choose_target_hole_for_source_peg(
    source_connectors: dict[str, Any],
    target_connectors: dict[str, Any],
    *,
    min_facing_score: float = 0.15,
    min_axis_opposition: float = -0.35,
) -> dict[str, Any]:
    """Select the target hole that physically faces the source peg.

    Hole axes are outward face normals. For insertion, the selected target hole should
    have its outward axis roughly pointing toward the source peg, while the source peg
    axis should point roughly opposite that outward hole axis.
    """
    source_peg = source_connectors["peg"]
    peg_tip = np.asarray(source_peg.get("tip_xyz") or source_peg["center_xyz"], dtype=np.float64)
    peg_axis = normalize(np.asarray(source_peg["axis_xyz"], dtype=np.float64))
    candidates = []
    for face, hole in target_connectors["holes"].items():
        hole_center = np.asarray(hole["center_xyz"], dtype=np.float64)
        hole_axis = normalize(np.asarray(hole["axis_xyz"], dtype=np.float64))
        hole_to_peg = normalize(peg_tip - hole_center)
        facing_score = float(np.dot(hole_axis, hole_to_peg))
        axis_opposition = float(np.dot(peg_axis, hole_axis))
        distance_m = float(np.linalg.norm(peg_tip - hole_center))
        # Higher is better. Axis opposition is ideal at -1, so subtract it.
        score = facing_score - 0.5 * axis_opposition - 0.1 * distance_m
        candidates.append(
            {
                "face": face,
                "hole": hole,
                "score": float(score),
                "facing_score": facing_score,
                "axis_opposition": axis_opposition,
                "peg_tip_to_hole_center_distance_m": distance_m,
                "eligible": bool(facing_score >= min_facing_score and axis_opposition <= min_axis_opposition),
            }
        )
    ranked = sorted(candidates, key=lambda item: item["score"], reverse=True)
    selected = ranked[0] if ranked else None
    return {
        "source_peg": source_peg,
        "selected_target_hole": selected,
        "ranked_target_holes": ranked,
        "selection_rule": {
            "min_facing_score": float(min_facing_score),
            "min_axis_opposition": float(min_axis_opposition),
            "note": "hole outward axis should face source peg; source peg axis should oppose hole outward axis",
        },
    }
