from __future__ import annotations

from pathlib import Path

import numpy as np
import yaml


def _matrix_from_dict(payload: dict) -> np.ndarray:
    if payload.get("matrix") is not None:
        return np.asarray(payload["matrix"], dtype=np.float64)
    raise KeyError("Expected matrix field in transform payload")


def _transform_point(matrix: np.ndarray, point_xyz: list[float] | np.ndarray) -> np.ndarray:
    point_h = np.ones(4, dtype=np.float64)
    point_h[:3] = np.asarray(point_xyz, dtype=np.float64)
    return (np.asarray(matrix, dtype=np.float64) @ point_h)[:3]


class PlanarCalibration:
    def __init__(self, calibration_path: str | Path):
        self.path = Path(calibration_path)
        self.payload = yaml.safe_load(self.path.read_text(encoding="utf-8")) if self.path.exists() else {}
        self.repo_root = self.path.resolve().parents[1] if self.path.exists() else Path.cwd()
        self._eye_to_hand_payload = self._load_eye_to_hand_payload()

    @property
    def enabled(self) -> bool:
        return bool(self.payload.get("homography", {}).get("enabled", False)) or bool(
            self.payload.get("eye_to_hand", {}).get("enabled", False)
        )

    @property
    def homography(self) -> list[list[float]]:
        return self.payload.get("homography", {}).get(
            "matrix", [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]]
        )

    def _load_eye_to_hand_payload(self) -> dict:
        eye_cfg = self.payload.get("eye_to_hand", {})
        if not eye_cfg.get("enabled", False):
            return {}
        calibration_file = eye_cfg.get("calibration_file")
        if not calibration_file:
            return {}
        candidate = Path(calibration_file)
        if not candidate.is_absolute():
            candidate = self.repo_root / calibration_file
        if not candidate.exists():
            return {}
        return yaml.safe_load(candidate.read_text(encoding="utf-8")) or {}

    @property
    def eye_to_hand_enabled(self) -> bool:
        return bool(self.payload.get("eye_to_hand", {}).get("enabled", False)) and bool(self._eye_to_hand_payload)

    @property
    def workspace_plane_model(self) -> dict:
        return self.payload.get("eye_to_hand", {}).get("workspace_plane", {}) or {}

    def _pixel_ray_in_camera(self, pixel_xy: list[float]) -> np.ndarray:
        intrinsics = self._eye_to_hand_payload.get("camera_intrinsics", {})
        fx = float(intrinsics["fx"])
        fy = float(intrinsics["fy"])
        ppx = float(intrinsics["ppx"])
        ppy = float(intrinsics["ppy"])
        u, v = float(pixel_xy[0]), float(pixel_xy[1])
        ray = np.asarray([(u - ppx) / fx, (v - ppy) / fy, 1.0], dtype=np.float64)
        return ray / np.linalg.norm(ray)

    def _pixel_to_world_via_eye_to_hand(self, pixel_xy: list[float]) -> list[float] | None:
        calibration = self._eye_to_hand_payload.get("calibration", {})
        if "T_base_camera" not in calibration:
            return None
        T_base_camera = _matrix_from_dict(calibration["T_base_camera"])
        camera_origin_base = _transform_point(T_base_camera, [0.0, 0.0, 0.0])
        ray_camera = self._pixel_ray_in_camera(pixel_xy)
        ray_tip_base = _transform_point(T_base_camera, ray_camera.tolist())
        ray_dir_base = ray_tip_base - camera_origin_base
        plane_model = self.workspace_plane_model
        if plane_model.get("enabled", False):
            normal = np.asarray(plane_model.get("normal", [0.0, 0.0, 1.0]), dtype=np.float64)
            offset_d = float(plane_model.get("offset_d", 0.0))
            denom = float(np.dot(normal, ray_dir_base))
            if abs(denom) < 1e-9:
                return None
            scale = -float(np.dot(normal, camera_origin_base) + offset_d) / denom
        else:
            if abs(ray_dir_base[2]) < 1e-9:
                return None
            plane_z = float(self.payload.get("eye_to_hand", {}).get("workspace_plane_z_m", 0.03))
            scale = (plane_z - camera_origin_base[2]) / ray_dir_base[2]
        if scale <= 0.0:
            return None
        hit = camera_origin_base + scale * ray_dir_base
        return [float(hit[0]), float(hit[1])]

    def pixel_to_world(self, pixel_xy: list[float]) -> list[float]:
        if self.eye_to_hand_enabled:
            world_xy = self._pixel_to_world_via_eye_to_hand(pixel_xy)
            if world_xy is not None:
                return world_xy
        if self.payload.get("homography", {}).get("enabled", False):
            H = np.asarray(self.homography, dtype=np.float64)
            pixel = np.asarray([float(pixel_xy[0]), float(pixel_xy[1]), 1.0], dtype=np.float64)
            mapped = H @ pixel
            if abs(mapped[2]) > 1e-9:
                mapped = mapped / mapped[2]
                return [float(mapped[0]), float(mapped[1])]
        return list(pixel_xy)

    def workspace_z_at(self, x: float, y: float) -> float | None:
        plane_model = self.workspace_plane_model
        if plane_model.get("enabled", False):
            normal = np.asarray(plane_model.get("normal", [0.0, 0.0, 1.0]), dtype=np.float64)
            if abs(float(normal[2])) < 1e-9:
                return None
            offset_d = float(plane_model.get("offset_d", 0.0))
            return float(-(normal[0] * float(x) + normal[1] * float(y) + offset_d) / normal[2])
        plane_z = self.payload.get("eye_to_hand", {}).get("workspace_plane_z_m")
        return float(plane_z) if plane_z is not None else None
