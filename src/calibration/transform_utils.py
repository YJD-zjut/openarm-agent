from __future__ import annotations

from typing import Any

import numpy as np
from scipy.spatial.transform import Rotation


def identity_matrix() -> np.ndarray:
    return np.eye(4, dtype=np.float64)


def matrix_from_translation_quaternion(
    translation: list[float] | tuple[float, float, float],
    quaternion: list[float] | tuple[float, float, float, float],
) -> np.ndarray:
    matrix = identity_matrix()
    matrix[:3, :3] = Rotation.from_quat(quaternion).as_matrix()
    matrix[:3, 3] = np.asarray(translation, dtype=np.float64)
    return matrix


def matrix_from_rvec_tvec(rvec: np.ndarray, tvec: np.ndarray) -> np.ndarray:
    import cv2

    matrix = identity_matrix()
    rotation_matrix, _ = cv2.Rodrigues(np.asarray(rvec, dtype=np.float64).reshape(3, 1))
    matrix[:3, :3] = rotation_matrix
    matrix[:3, 3] = np.asarray(tvec, dtype=np.float64).reshape(3)
    return matrix


def invert_transform(matrix: np.ndarray) -> np.ndarray:
    rotation = matrix[:3, :3]
    translation = matrix[:3, 3]
    inverted = identity_matrix()
    inverted[:3, :3] = rotation.T
    inverted[:3, 3] = -rotation.T @ translation
    return inverted


def compose_transforms(*matrices: np.ndarray) -> np.ndarray:
    result = identity_matrix()
    for matrix in matrices:
        result = result @ np.asarray(matrix, dtype=np.float64)
    return result


def translation_quaternion_from_matrix(matrix: np.ndarray) -> tuple[list[float], list[float]]:
    translation = matrix[:3, 3].astype(float).tolist()
    quaternion = Rotation.from_matrix(matrix[:3, :3]).as_quat().astype(float).tolist()
    return translation, quaternion


def matrix_to_dict(matrix: np.ndarray) -> dict[str, Any]:
    translation, quaternion = translation_quaternion_from_matrix(matrix)
    return {
        "translation": translation,
        "quaternion": quaternion,
        "matrix": np.asarray(matrix, dtype=np.float64).round(12).tolist(),
    }


def matrix_from_dict(payload: dict[str, Any]) -> np.ndarray:
    if payload.get("matrix") is not None:
        return np.asarray(payload["matrix"], dtype=np.float64)
    return matrix_from_translation_quaternion(payload["translation"], payload["quaternion"])


def transform_point(matrix: np.ndarray, point_xyz: list[float] | np.ndarray) -> np.ndarray:
    point_h = np.ones(4, dtype=np.float64)
    point_h[:3] = np.asarray(point_xyz, dtype=np.float64)
    return (np.asarray(matrix, dtype=np.float64) @ point_h)[:3]


def average_transforms(matrices: list[np.ndarray]) -> np.ndarray:
    if not matrices:
        raise ValueError("No transforms provided for averaging")
    translations = np.asarray([matrix[:3, 3] for matrix in matrices], dtype=np.float64)
    rotations = Rotation.from_matrix([matrix[:3, :3] for matrix in matrices])
    averaged = identity_matrix()
    averaged[:3, 3] = translations.mean(axis=0)
    averaged[:3, :3] = rotations.mean().as_matrix()
    return averaged


def relative_transform_error(lhs: np.ndarray, rhs: np.ndarray) -> tuple[float, float]:
    delta = invert_transform(lhs) @ rhs
    translation_error_m = float(np.linalg.norm(delta[:3, 3]))
    rotation_error_deg = float(np.degrees(Rotation.from_matrix(delta[:3, :3]).magnitude()))
    return translation_error_m, rotation_error_deg
