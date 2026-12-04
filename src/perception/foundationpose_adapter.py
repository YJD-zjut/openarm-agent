from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
import yaml


def _matrix(value: Any, name: str) -> np.ndarray:
    matrix = np.asarray(value, dtype=np.float64)
    if matrix.shape != (4, 4):
        raise ValueError(f"{name} must be a 4x4 matrix, got {matrix.shape}")
    if not np.all(np.isfinite(matrix)):
        raise ValueError(f"{name} contains non-finite values")
    return matrix


def load_foundationpose_result(path: Path) -> np.ndarray:
    """Load the shared FoundationPose/MegaPose T_camera_block contract."""
    payload = json.loads(path.read_text(encoding="utf-8"))
    if "T_camera_block" not in payload:
        raise ValueError(f"{path} is missing required field T_camera_block")
    return _matrix(payload["T_camera_block"], "T_camera_block")


def load_T_base_camera(path: Path) -> np.ndarray:
    payload = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    calibration = payload.get("calibration", payload)
    value = calibration.get("T_base_camera")
    if value is None:
        raise ValueError(f"{path} is missing calibration.T_base_camera")
    if isinstance(value, dict):
        value = value.get("matrix")
        if value is None:
            raise ValueError(f"{path} T_base_camera is missing matrix")
    return _matrix(value, "T_base_camera")


def block_pose_in_base(result_path: Path, calibration_path: Path) -> list[list[float]]:
    """Convert FoundationPose camera-frame output into the assembly base frame."""
    T_camera_block = load_foundationpose_result(result_path)
    T_base_camera = load_T_base_camera(calibration_path)
    return (T_base_camera @ T_camera_block).tolist()


def update_block_pose(graph, block_id: str, result_path: Path, calibration_path: Path, *, color: str | None = None):
    pose = block_pose_in_base(result_path, calibration_path)
    graph.add_block(block_id, color=color, pose=pose)
    return graph.get_block(block_id)
