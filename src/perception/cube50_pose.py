from __future__ import annotations

import numpy as np
import cv2

from perception.block_pose6d_estimator import Pose6DResult, estimate_block_pose_from_points


def estimate_top_square_orientation(points_base: np.ndarray, plane_normal: np.ndarray,
                                    plane_offset_d: float, *, nominal_size_m: float = 0.05,
                                    seed: int = 0) -> tuple[np.ndarray, float, dict]:
    """Estimate a tabletop cube's yaw modulo 90 degrees from its top footprint."""
    points = np.asarray(points_base, dtype=float)
    normal, offset = upward_table_plane(plane_normal, plane_offset_d)
    heights = points @ normal + offset
    top = points[(heights >= nominal_size_m - 0.008) &
                 (heights <= nominal_size_m + 0.014)]
    if len(top) < 120:
        raise ValueError("insufficient top-face depth points for cube yaw")
    x_axis = np.array([1., 0., 0.])
    x_axis -= np.dot(x_axis, normal) * normal
    x_axis /= np.linalg.norm(x_axis)
    y_axis = np.cross(normal, x_axis)
    footprint = np.column_stack((top @ x_axis, top @ y_axis)).astype(np.float32)

    def rectangle_angle(samples: np.ndarray) -> tuple[float, np.ndarray]:
        rect = cv2.minAreaRect(samples)
        corners = cv2.boxPoints(rect)
        edge = corners[1] - corners[0]
        yaw = (np.degrees(np.arctan2(edge[1], edge[0])) + 45.) % 90. - 45.
        return float(yaw), np.sort(np.asarray(rect[1], dtype=float))

    yaw_deg, side_lengths = rectangle_angle(footprint)
    if np.any(side_lengths < nominal_size_m - 0.013) or np.any(side_lengths > nominal_size_m + 0.013):
        raise ValueError(f"top footprint dimensions {side_lengths.tolist()} do not match a 50 mm cube")
    rng = np.random.default_rng(seed)
    deviations = []
    for _ in range(16):
        sample = footprint[rng.choice(len(footprint), size=int(0.8 * len(footprint)), replace=False)]
        sample_yaw, _ = rectangle_angle(sample)
        deviations.append(abs((sample_yaw - yaw_deg + 45.) % 90. - 45.))
    uncertainty_deg = max(3.0, 1.5 * float(np.percentile(deviations, 90)))
    yaw_rad = np.deg2rad(yaw_deg)
    cube_x = np.cos(yaw_rad) * x_axis + np.sin(yaw_rad) * y_axis
    cube_y = np.cross(normal, cube_x)
    rotation = np.column_stack((cube_x, cube_y, normal))
    return rotation, uncertainty_deg, {
        "top_face_points": int(len(top)),
        "top_footprint_size_m": side_lengths.tolist(),
        "yaw_mod_90_deg": yaw_deg,
        "yaw_uncertainty_deg": uncertainty_deg,
    }


def upward_table_plane(normal: np.ndarray, offset_d: float) -> tuple[np.ndarray, float]:
    direction = np.asarray(normal, dtype=float)
    if direction.shape != (3,) or not np.all(np.isfinite(direction)) or not np.isfinite(offset_d):
        raise ValueError("table plane must contain finite normal and offset")
    length = float(np.linalg.norm(direction))
    if length < 1e-9 or abs(float(direction[2])) / length < 0.5:
        raise ValueError("table plane must be approximately horizontal")
    direction = direction / length
    offset = float(offset_d) / length
    if direction[2] < 0:
        direction, offset = -direction, -offset
    return direction, offset


def estimate_tabletop_cube50(points_base: np.ndarray, plane_normal: np.ndarray,
                            plane_offset_d: float, *, min_points: int = 40,
                            min_height_m: float = 0.008, max_height_m: float = 0.07) -> Pose6DResult:
    points = np.asarray(points_base, dtype=float)
    if points.ndim != 2 or points.shape[1] != 3 or not np.all(np.isfinite(points)):
        raise ValueError("points_base must be a finite Nx3 array")
    normal, offset = upward_table_plane(plane_normal, plane_offset_d)
    heights = points @ normal + offset
    cube_points = points[(heights >= min_height_m) & (heights <= max_height_m)]
    if len(cube_points) < min_points:
        raise ValueError(f"only {len(cube_points)} cube points above the table")
    result = estimate_block_pose_from_points(
        block="red_block", points_base=cube_points,
        plane_normal=normal, plane_offset_d=offset,
        nominal_size_m=0.05, connector_cfg=None,
    )
    top_height = result.quality["top_height_above_plane_m"]
    if not 0.035 <= top_height <= 0.065:
        raise ValueError(f"cube top height {top_height:.3f} m is inconsistent with a 50 mm cube")
    planar_errors = result.quality["planar_size_error_m"]
    if max(planar_errors) > 0.015:
        raise ValueError(f"insufficient 50 mm cube surface coverage: planar size errors {planar_errors}")
    return result
