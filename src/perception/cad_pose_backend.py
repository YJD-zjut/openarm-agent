from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
from typing import Any, Protocol

import numpy as np

from perception.block_connectors import connector_candidates_from_block_pose
from perception.block_pose6d_estimator import rotation_matrix_to_quaternion_xyzw


@dataclass(frozen=True)
class RGBDMaskPoseInput:
    """Serializable input package for CAD-based 6D pose estimators."""

    block: str
    frame_id: str
    rgb_path: Path
    depth_path: Path
    mask_path: Path
    intrinsics: dict[str, float]
    mesh_path: Path
    metadata_path: Path | None = None
    depth_scale: float = 1.0

    def to_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "block": self.block,
            "frame_id": self.frame_id,
            "rgb_path": str(self.rgb_path),
            "depth_path": str(self.depth_path),
            "mask_path": str(self.mask_path),
            "intrinsics": {key: float(value) for key, value in self.intrinsics.items()},
            "mesh_path": str(self.mesh_path),
            "depth_scale": float(self.depth_scale),
        }
        if self.metadata_path is not None:
            payload["metadata_path"] = str(self.metadata_path)
        return payload

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "RGBDMaskPoseInput":
        return cls(
            block=str(payload["block"]),
            frame_id=str(payload.get("frame_id", "camera_color_optical_frame")),
            rgb_path=Path(payload["rgb_path"]),
            depth_path=Path(payload["depth_path"]),
            mask_path=Path(payload["mask_path"]),
            intrinsics=dict(payload["intrinsics"]),
            mesh_path=Path(payload["mesh_path"]),
            metadata_path=Path(payload["metadata_path"]) if payload.get("metadata_path") else None,
            depth_scale=float(payload.get("depth_scale", 1.0)),
        )

    def write_json(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(self.to_dict(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


@dataclass(frozen=True)
class CadPoseResult:
    block: str
    frame_id: str
    backend: str
    T_camera_block: np.ndarray
    confidence: float | None
    quality: dict[str, Any]
    connector_candidates_camera: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        rotation = np.asarray(self.T_camera_block, dtype=np.float64)[:3, :3]
        return {
            "block": self.block,
            "frame_id": self.frame_id,
            "backend": self.backend,
            "T_camera_block": np.asarray(self.T_camera_block, dtype=np.float64).tolist(),
            "center_camera_xyz": [float(v) for v in np.asarray(self.T_camera_block)[:3, 3]],
            "quaternion_camera_block_xyzw": rotation_matrix_to_quaternion_xyzw(rotation),
            "confidence": None if self.confidence is None else float(self.confidence),
            "quality": self.quality,
            "connector_candidates_camera": self.connector_candidates_camera,
        }

    @classmethod
    def from_transform(
        cls,
        *,
        block: str,
        frame_id: str,
        backend: str,
        T_camera_block: np.ndarray,
        confidence: float | None = None,
        quality: dict[str, Any] | None = None,
    ) -> "CadPoseResult":
        transform = np.asarray(T_camera_block, dtype=np.float64)
        if transform.shape != (4, 4):
            raise ValueError(f"Expected 4x4 T_camera_block, got {transform.shape}")
        return cls(
            block=block,
            frame_id=frame_id,
            backend=backend,
            T_camera_block=transform,
            confidence=confidence,
            quality=quality or {},
            connector_candidates_camera=connector_candidates_from_block_pose(transform),
        )

    @classmethod
    def from_cad_icp_payload(cls, payload: dict[str, Any]) -> "CadPoseResult":
        icp = payload["icp"]
        return cls.from_transform(
            block=str(payload["block"]),
            frame_id=str(payload.get("frame_id", "camera_color_optical_frame")),
            backend="cad_icp",
            T_camera_block=np.asarray(icp["T_camera_block"], dtype=np.float64),
            confidence=float(icp.get("fitness", 0.0)),
            quality={
                "fitness": float(icp.get("fitness", 0.0)),
                "inlier_rmse": float(icp.get("inlier_rmse", 0.0)),
                "threshold_m": float(icp.get("threshold_m", 0.0)),
                "source_stage": payload.get("stage"),
            },
        )

    def write_json(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(self.to_dict(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


class CadPoseBackend(Protocol):
    name: str

    def estimate(self, pose_input: RGBDMaskPoseInput) -> CadPoseResult:
        ...


class ExternalCommandCadPoseBackend:
    """Placeholder adapter for FoundationPose/MegaPose style runners.

    The external runner contract is intentionally simple: read an input package JSON
    and write a result JSON containing a 4x4 ``T_camera_block``. This keeps the
    robotics code independent of whichever heavy 6D pose stack is installed later.
    """

    name = "external_cad_pose"

    def __init__(self, command: list[str], output_json: Path) -> None:
        self.command = command
        self.output_json = output_json

    def estimate(self, pose_input: RGBDMaskPoseInput) -> CadPoseResult:
        raise RuntimeError(
            "External CAD pose execution is not enabled inside this adapter yet. "
            "Use scripts/prepare_cad_pose_input.py to create the RGB-D package, "
            "run FoundationPose/MegaPose externally, then load its T_camera_block "
            "through CadPoseResult.from_transform()."
        )
