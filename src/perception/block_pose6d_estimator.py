from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Any

import numpy as np


@dataclass(frozen=True)
class Pose6DResult:
    block: str
    T_base_block: np.ndarray
    center_base_xyz: np.ndarray
    rotation_base_block: np.ndarray
    connector_T_base: np.ndarray | None
    connector_axis_base: np.ndarray | None
    quality: dict[str, Any]


def normalize(vector: np.ndarray, fallback: np.ndarray | None = None) -> np.ndarray:
    value = np.asarray(vector, dtype=np.float64)
    norm = float(np.linalg.norm(value))
    if norm < 1e-9:
        if fallback is None:
            raise ValueError("Cannot normalize near-zero vector")
        return normalize(fallback)
    return value / norm


def make_transform(rotation: np.ndarray, translation: np.ndarray) -> np.ndarray:
    transform = np.eye(4, dtype=np.float64)
    transform[:3, :3] = np.asarray(rotation, dtype=np.float64)
    transform[:3, 3] = np.asarray(translation, dtype=np.float64)
    return transform


def stable_planar_basis(points_base: np.ndarray, plane_normal: np.ndarray) -> tuple[np.ndarray, np.ndarray, dict[str, Any]]:
    normal = normalize(plane_normal, fallback=np.array([0.0, 0.0, 1.0]))
    centered = points_base - np.mean(points_base, axis=0)
    planar = centered - (centered @ normal)[:, None] * normal[None, :]
    covariance = planar.T @ planar / max(1, planar.shape[0] - 1)
    eigvals, eigvecs = np.linalg.eigh(covariance)
    order = np.argsort(eigvals)[::-1]
    primary = normalize(eigvecs[:, order[0]])
    secondary = normalize(np.cross(normal, primary))
    primary = normalize(np.cross(secondary, normal))
    if np.linalg.det(np.column_stack([primary, secondary, normal])) < 0:
        secondary = -secondary
    quality = {
        "planar_eigenvalues": [float(v) for v in eigvals[order]],
        "planar_anisotropy": float(eigvals[order[0]] / max(1e-12, eigvals[order[1]])),
    }
    return primary, secondary, quality


def estimate_block_pose_from_points(
    block: str,
    points_base: np.ndarray,
    plane_normal: np.ndarray,
    plane_offset_d: float,
    nominal_size_m: float,
    connector_cfg: dict[str, Any] | None = None,
) -> Pose6DResult:
    if points_base.ndim != 2 or points_base.shape[1] != 3:
        raise ValueError(f"Expected Nx3 points, got {points_base.shape}")
    if points_base.shape[0] < 10:
        raise ValueError(f"Too few points for 6D pose fitting: {points_base.shape[0]}")

    normal = normalize(np.asarray(plane_normal, dtype=np.float64), fallback=np.array([0.0, 0.0, 1.0]))
    signed_height = points_base @ normal + float(plane_offset_d)
    top_height = float(np.percentile(signed_height, 95))
    bottom_on_plane = -float(plane_offset_d) * normal

    # For a table-supported cube, the most reliable position is planar median + nominal half-height.
    planar_center = np.median(points_base - signed_height[:, None] * normal[None, :], axis=0)
    center = planar_center + normal * (float(nominal_size_m) * 0.5)

    x_axis, y_axis, basis_quality = stable_planar_basis(points_base, normal)
    z_axis = normal
    rotation = np.column_stack([x_axis, y_axis, z_axis])
    T_base_block = make_transform(rotation, center)

    local = (rotation.T @ (points_base - center).T).T
    extent = np.percentile(local, 95, axis=0) - np.percentile(local, 5, axis=0)
    size_error = np.abs(extent[:2] - float(nominal_size_m))
    yaw_ambiguous = bool(abs(float(extent[0] - extent[1])) < 0.004)

    connector_T = None
    connector_axis = None
    if connector_cfg:
        connector_xyz = np.asarray(connector_cfg.get("local_xyz_m", [0.0, 0.0, nominal_size_m * 0.5]), dtype=np.float64)
        connector_axis_local = normalize(
            np.asarray(connector_cfg.get("axis_local", [0.0, 0.0, 1.0]), dtype=np.float64),
            fallback=np.array([0.0, 0.0, 1.0]),
        )
        connector_pos = (T_base_block @ np.array([connector_xyz[0], connector_xyz[1], connector_xyz[2], 1.0]))[:3]
        connector_axis = normalize(rotation @ connector_axis_local)
        connector_T = make_transform(rotation, connector_pos)

    quality: dict[str, Any] = {
        **basis_quality,
        "num_points": int(points_base.shape[0]),
        "nominal_size_m": float(nominal_size_m),
        "extent_block_frame_p05_p95_m": [float(v) for v in extent],
        "planar_size_error_m": [float(v) for v in size_error],
        "top_height_above_plane_m": top_height,
        "yaw_ambiguous_for_square_block": yaw_ambiguous,
        "note": (
            "Square blocks have inherent 90/180 degree yaw ambiguity from cuboid geometry alone; "
            "connector/keypoint evidence is required to disambiguate peg/hole rotation."
        ),
    }

    return Pose6DResult(
        block=block,
        T_base_block=T_base_block,
        center_base_xyz=center,
        rotation_base_block=rotation,
        connector_T_base=connector_T,
        connector_axis_base=connector_axis,
        quality=quality,
    )


def rotation_matrix_to_quaternion_xyzw(rotation: np.ndarray) -> list[float]:
    # Small local implementation avoids requiring scipy in lightweight callers.
    matrix = np.asarray(rotation, dtype=np.float64)
    trace = float(np.trace(matrix))
    if trace > 0.0:
        s = math.sqrt(trace + 1.0) * 2.0
        qw = 0.25 * s
        qx = (matrix[2, 1] - matrix[1, 2]) / s
        qy = (matrix[0, 2] - matrix[2, 0]) / s
        qz = (matrix[1, 0] - matrix[0, 1]) / s
    else:
        idx = int(np.argmax(np.diag(matrix)))
        if idx == 0:
            s = math.sqrt(1.0 + matrix[0, 0] - matrix[1, 1] - matrix[2, 2]) * 2.0
            qw = (matrix[2, 1] - matrix[1, 2]) / s
            qx = 0.25 * s
            qy = (matrix[0, 1] + matrix[1, 0]) / s
            qz = (matrix[0, 2] + matrix[2, 0]) / s
        elif idx == 1:
            s = math.sqrt(1.0 + matrix[1, 1] - matrix[0, 0] - matrix[2, 2]) * 2.0
            qw = (matrix[0, 2] - matrix[2, 0]) / s
            qx = (matrix[0, 1] + matrix[1, 0]) / s
            qy = 0.25 * s
            qz = (matrix[1, 2] + matrix[2, 1]) / s
        else:
            s = math.sqrt(1.0 + matrix[2, 2] - matrix[0, 0] - matrix[1, 1]) * 2.0
            qw = (matrix[1, 0] - matrix[0, 1]) / s
            qx = (matrix[0, 2] + matrix[2, 0]) / s
            qy = (matrix[1, 2] + matrix[2, 1]) / s
            qz = 0.25 * s
    quat = np.asarray([qx, qy, qz, qw], dtype=np.float64)
    quat /= max(1e-12, float(np.linalg.norm(quat)))
    return [float(v) for v in quat]


def pose_result_to_dict(result: Pose6DResult) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "block": result.block,
        "T_base_block": result.T_base_block.tolist(),
        "center_base_xyz": [float(v) for v in result.center_base_xyz],
        "quaternion_base_block_xyzw": rotation_matrix_to_quaternion_xyzw(result.rotation_base_block),
        "rotation_base_block": result.rotation_base_block.tolist(),
        "quality": result.quality,
    }
    if result.connector_T_base is not None:
        payload["connector"] = {
            "T_base_connector": result.connector_T_base.tolist(),
            "position_base_xyz": [float(v) for v in result.connector_T_base[:3, 3]],
            "axis_base": [float(v) for v in result.connector_axis_base],
            "quaternion_base_connector_xyzw": rotation_matrix_to_quaternion_xyzw(result.connector_T_base[:3, :3]),
        }
    return payload
