from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy.spatial.transform import Rotation


@dataclass(frozen=True)
class ReorientationPlan:
    post_grasp_pose: np.ndarray
    post_block_pose: np.ndarray
    required: bool
    rotation_angle_rad: float


def plan_reorientation(lift_tcp: np.ndarray, lift_block: np.ndarray,
                       attachment_face_local: np.ndarray, attachment_direction: np.ndarray,
                       *, tolerance_rad: float = np.deg2rad(5.0)) -> ReorientationPlan:
    """Rotate a grasped cube at lift height; preserve the fixed TCP-to-cube transform."""
    tcp = np.asarray(lift_tcp, dtype=float)
    block = np.asarray(lift_block, dtype=float)
    face = np.asarray(attachment_face_local, dtype=float)
    direction = np.asarray(attachment_direction, dtype=float)
    if (tcp.shape != (4, 4) or block.shape != (4, 4) or face.shape != (3,) or direction.shape != (3,)
            or not all(np.all(np.isfinite(value)) for value in (tcp, block, face, direction))
            or not np.isclose(np.linalg.norm(face), 1.0)
            or not np.isclose(np.linalg.norm(direction), 1.0)
            or not np.isfinite(tolerance_rad) or tolerance_rad < 0):
        raise ValueError("invalid reorientation inputs")
    current_normal = block[:3, :3] @ face
    desired_normal = -direction
    angle = float(np.arccos(np.clip(np.dot(current_normal, desired_normal), -1.0, 1.0)))
    if angle <= tolerance_rad:
        return ReorientationPlan(tcp.copy(), block.copy(), False, 0.0)
    rotation = Rotation.align_vectors([desired_normal], [current_normal])[0].as_matrix()
    post_block = block.copy()
    post_block[:3, :3] = rotation @ block[:3, :3]
    tcp_to_block = np.linalg.inv(tcp) @ block
    post_tcp = post_block @ np.linalg.inv(tcp_to_block)
    return ReorientationPlan(post_tcp, post_block, True, angle)
