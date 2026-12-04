from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class GraspCenterAlignment:
    block_center: np.ndarray
    contact_center_at_block_height: np.ndarray
    planar_delta: np.ndarray
    approach_distance_m: float


def compute_grasp_center_alignment(
    block_center: np.ndarray,
    tcp_pose: np.ndarray,
    plane_normal: np.ndarray,
    plane_offset_d: float,
    *,
    block_center_height_m: float = 0.025,
    tcp_to_grasp_center: np.ndarray,
    approach_direction_base: np.ndarray,
) -> GraspCenterAlignment:
    """Predict contact-center error after translation with fixed orientation.

    Use the executor's actual approach direction; world-Z descent does not
    follow the tool axis when the wrist is tilted.
    """
    block = np.asarray(block_center, dtype=float)
    tcp = np.asarray(tcp_pose, dtype=float)
    normal = np.asarray(plane_normal, dtype=float)
    offset_local = np.asarray(tcp_to_grasp_center, dtype=float)
    approach = np.asarray(approach_direction_base, dtype=float)
    if block.shape != (3,) or tcp.shape != (4, 4) or normal.shape != (3,) or offset_local.shape != (3,) or approach.shape != (3,):
        raise ValueError("block center, TCP pose, plane normal and tool axis have invalid shapes")
    if not all(np.all(np.isfinite(value)) for value in (block, tcp, normal, offset_local, approach)):
        raise ValueError("alignment inputs must be finite")
    if not np.isfinite(plane_offset_d) or not np.isfinite(block_center_height_m):
        raise ValueError("plane offset and block height must be finite")
    normal_norm = float(np.linalg.norm(normal))
    axis_norm = float(np.linalg.norm(approach))
    if normal_norm < 1e-9 or axis_norm < 1e-9:
        raise ValueError("plane normal and tool axis must be nonzero")
    normal = normal / normal_norm
    offset = float(plane_offset_d) / normal_norm
    if normal[2] < 0.0:
        normal, offset = -normal, -offset
    rotation = tcp[:3, :3]
    if not np.allclose(rotation.T @ rotation, np.eye(3), atol=1e-6) or not np.isclose(np.linalg.det(rotation), 1.0):
        raise ValueError("TCP rotation must be a proper rotation matrix")
    axis_world = approach / axis_norm
    denominator = float(np.dot(normal, axis_world))
    if denominator > -0.2:
        raise ValueError("approach must point toward the tabletop")

    tcp_position = tcp[:3, 3] + rotation @ offset_local
    parameter = (
        float(block_center_height_m) - (float(np.dot(normal, tcp_position)) + offset)
    ) / denominator
    if parameter < 0:
        raise ValueError("contact center is already below the target plane")
    intersection = tcp_position + parameter * axis_world
    delta = block - intersection
    delta -= normal * float(np.dot(normal, delta))
    return GraspCenterAlignment(block.copy(), intersection, delta, float(parameter))


def desired_tcp_pose_for_grasp(
    block_center: np.ndarray,
    tcp_rotation: np.ndarray,
    tcp_to_grasp_center: np.ndarray,
) -> np.ndarray:
    block = np.asarray(block_center, dtype=float)
    rotation = np.asarray(tcp_rotation, dtype=float)
    offset = np.asarray(tcp_to_grasp_center, dtype=float)
    if block.shape != (3,) or rotation.shape != (3, 3) or offset.shape != (3,):
        raise ValueError("invalid grasp-center geometry shapes")
    if not all(np.all(np.isfinite(value)) for value in (block, rotation, offset)):
        raise ValueError("grasp-center geometry must be finite")
    pose = np.eye(4)
    pose[:3, :3] = rotation
    pose[:3, 3] = block - rotation @ offset
    return pose
