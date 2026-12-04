from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import yaml


def normalize(vector: np.ndarray) -> np.ndarray:
    norm = float(np.linalg.norm(vector))
    if norm < 1e-12:
        raise ValueError(f"Cannot normalize near-zero vector: {vector.tolist()}")
    return vector / norm


def transform_point(transform: np.ndarray, point_xyz: list[float]) -> np.ndarray:
    point = np.asarray([point_xyz[0], point_xyz[1], point_xyz[2], 1.0], dtype=np.float64)
    return (np.asarray(transform, dtype=np.float64) @ point)[:3]


def transform_axis(transform: np.ndarray, axis_xyz: list[float]) -> np.ndarray:
    return normalize(np.asarray(transform, dtype=np.float64)[:3, :3] @ np.asarray(axis_xyz, dtype=np.float64))


@dataclass(frozen=True)
class ConnectorPose:
    name: str
    connector_type: str
    T_world_connector: np.ndarray
    axis_world: np.ndarray
    diameter_m: float | None = None
    height_m: float | None = None
    depth_m: float | None = None

    def to_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "name": self.name,
            "type": self.connector_type,
            "T_world_connector": np.asarray(self.T_world_connector, dtype=np.float64).tolist(),
            "position_world": [float(v) for v in np.asarray(self.T_world_connector)[:3, 3]],
            "axis_world": [float(v) for v in self.axis_world],
        }
        if self.diameter_m is not None:
            payload["diameter_m"] = float(self.diameter_m)
        if self.height_m is not None:
            payload["height_m"] = float(self.height_m)
        if self.depth_m is not None:
            payload["depth_m"] = float(self.depth_m)
        return payload


class ConnectorTemplateLibrary:
    def __init__(self, templates: dict[str, Any]):
        self.templates = templates

    @classmethod
    def from_yaml(cls, path: Path) -> "ConnectorTemplateLibrary":
        payload = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        return cls(payload)

    def connector_pose(
        self,
        block_type: str,
        connector_name: str,
        T_world_block: np.ndarray,
    ) -> ConnectorPose:
        try:
            spec = self.templates[block_type]["connectors"][connector_name]
        except KeyError as exc:
            raise ValueError(f"Unknown connector template: {block_type}.{connector_name}") from exc
        transform = np.asarray(T_world_block, dtype=np.float64)
        if transform.shape != (4, 4):
            raise ValueError(f"Expected 4x4 T_world_block, got {transform.shape}")
        T_world_connector = np.eye(4, dtype=np.float64)
        T_world_connector[:3, :3] = transform[:3, :3]
        T_world_connector[:3, 3] = transform_point(transform, list(spec["local_xyz_m"]))
        axis_world = transform_axis(transform, list(spec["axis_local"]))
        return ConnectorPose(
            name=connector_name,
            connector_type=str(spec["type"]),
            T_world_connector=T_world_connector,
            axis_world=axis_world,
            diameter_m=spec.get("diameter_m"),
            height_m=spec.get("height_m"),
            depth_m=spec.get("depth_m"),
        )

    def all_connector_poses(self, block_type: str, T_world_block: np.ndarray) -> dict[str, ConnectorPose]:
        try:
            names = self.templates[block_type]["connectors"].keys()
        except KeyError as exc:
            raise ValueError(f"Unknown block template: {block_type}") from exc
        return {name: self.connector_pose(block_type, name, T_world_block) for name in names}
