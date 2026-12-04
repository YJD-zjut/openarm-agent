from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from perception.connector_pose import ConnectorTemplateLibrary, normalize, transform_axis, transform_point


DEFAULT_GRASPABLE_FACES = (
    "left_hole",
    "right_hole",
    "front_hole",
    "back_hole",
    "bottom_hole",
)


@dataclass(frozen=True)
class GraspFaceCandidate:
    block_id: str
    block_type: str
    face: str
    arm: str
    score: float
    reasons: dict[str, float]
    T_world_grasp: np.ndarray
    grasp_position_world: np.ndarray
    approach_axis_world: np.ndarray
    face_normal_world: np.ndarray
    blocked_connectors: list[str]

    def to_dict(self) -> dict[str, Any]:
        return {
            "block_id": self.block_id,
            "block_type": self.block_type,
            "face": self.face,
            "arm": self.arm,
            "score": float(self.score),
            "reasons": {key: float(value) for key, value in self.reasons.items()},
            "T_world_grasp": np.asarray(self.T_world_grasp, dtype=np.float64).round(12).tolist(),
            "grasp_position_world": [float(v) for v in self.grasp_position_world],
            "approach_axis_world": [float(v) for v in self.approach_axis_world],
            "face_normal_world": [float(v) for v in self.face_normal_world],
            "blocked_connectors": list(self.blocked_connectors),
        }


def select_grasp_faces(
    *,
    block_id: str,
    T_world_block: np.ndarray,
    avoid_connectors: list[str] | tuple[str, ...],
    arm: str,
    block_type: str = "block_20mm",
    template_path: Path = Path("config/connector_templates.yaml"),
    clearance_m: float = 0.035,
    top_grasp_penalty: float = 2.0,
) -> list[GraspFaceCandidate]:
    templates = ConnectorTemplateLibrary.from_yaml(template_path)
    block_template = templates.templates[block_type]
    connectors = block_template["connectors"]
    avoid = set(avoid_connectors)
    candidates: list[GraspFaceCandidate] = []

    for face in DEFAULT_GRASPABLE_FACES:
        if face not in connectors:
            continue
        spec = connectors[face]
        face_normal_world = transform_axis(T_world_block, list(spec["axis_local"]))
        # The selected side face defines the jaw-closing axis.  The hand must
        # approach the block from a separate, orthogonal direction; using the
        # hole normal for both axes puts the block in front of the jaws.
        block_center_world = np.asarray(T_world_block, dtype=np.float64)[:3, 3]
        block_z_world = transform_axis(T_world_block, [0.0, 0.0, 1.0])
        if abs(float(np.dot(block_z_world, face_normal_world))) > 0.9:
            block_z_world = transform_axis(T_world_block, [1.0, 0.0, 0.0])
        approach_axis_world = normalize(block_z_world)
        grasp_position_world = block_center_world + approach_axis_world * clearance_m
        T_world_grasp = _make_grasp_frame(
            position=grasp_position_world,
            approach_axis_world=approach_axis_world,
            closing_axis_world=face_normal_world,
            T_world_block=np.asarray(T_world_block, dtype=np.float64),
        )

        is_avoided = 1.0 if face in avoid else 0.0
        is_side = 1.0 if face in ("left_hole", "right_hole", "front_hole", "back_hole") else 0.0
        is_bottom = 1.0 if face == "bottom_hole" else 0.0
        arm_preference = _arm_side_preference(face_normal_world, arm)
        reasons = {
            "not_reserved_connector": 1.0 - is_avoided,
            "side_face": is_side,
            "bottom_face_penalty": -is_bottom,
            "arm_side_preference": arm_preference,
        }
        score = (
            5.0 * (1.0 - is_avoided)
            + 2.0 * is_side
            + arm_preference
            - 5.0 * is_bottom
        )
        candidates.append(
            GraspFaceCandidate(
                block_id=block_id,
                block_type=block_type,
                face=face,
                arm=arm,
                score=score,
                reasons=reasons,
                T_world_grasp=T_world_grasp,
                grasp_position_world=grasp_position_world,
                approach_axis_world=approach_axis_world,
                face_normal_world=face_normal_world,
                blocked_connectors=[face],
            )
        )

    return sorted(candidates, key=lambda candidate: candidate.score, reverse=True)


def best_grasp_face(**kwargs: Any) -> GraspFaceCandidate:
    candidates = select_grasp_faces(**kwargs)
    if not candidates:
        raise ValueError("No grasp face candidates generated")
    best = candidates[0]
    if best.face in set(kwargs.get("avoid_connectors", [])):
        raise ValueError(f"Best grasp face still blocks reserved connector: {best.face}")
    return best


def _arm_side_preference(face_normal_world: np.ndarray, arm: str) -> float:
    y = float(np.asarray(face_normal_world, dtype=np.float64)[1])
    if arm == "left":
        return max(0.0, y)
    if arm == "right":
        return max(0.0, -y)
    return 0.0


def _make_grasp_frame(
    *,
    position: np.ndarray,
    approach_axis_world: np.ndarray,
    closing_axis_world: np.ndarray,
    T_world_block: np.ndarray,
) -> np.ndarray:
    # OpenArm hand convention: local +Y is the jaw closing direction and
    # local +Z points from the palm toward the fingers/TCP.
    z_axis = normalize(np.asarray(approach_axis_world, dtype=np.float64))
    y_axis = np.asarray(closing_axis_world, dtype=np.float64)
    y_axis = y_axis - np.dot(y_axis, z_axis) * z_axis
    if np.linalg.norm(y_axis) < 1e-9:
        block_x = normalize(np.asarray(T_world_block, dtype=np.float64)[:3, 0])
        y_axis = block_x - np.dot(block_x, z_axis) * z_axis
    y_axis = normalize(y_axis)
    x_axis = normalize(np.cross(y_axis, z_axis))
    y_axis = normalize(np.cross(z_axis, x_axis))
    T = np.eye(4, dtype=np.float64)
    T[:3, :3] = np.column_stack([x_axis, y_axis, z_axis])
    T[:3, 3] = np.asarray(position, dtype=np.float64)
    return T
