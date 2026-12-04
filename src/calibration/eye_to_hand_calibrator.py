from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import yaml
from scipy.optimize import least_squares
from scipy.spatial.transform import Rotation

from calibration.transform_utils import (
    average_transforms,
    compose_transforms,
    identity_matrix,
    invert_transform,
    matrix_from_dict,
    matrix_to_dict,
    relative_transform_error,
)


@dataclass
class EyeToHandCalibrationResult:
    T_base_camera: np.ndarray
    T_ee_target: np.ndarray
    num_samples_used: int
    mean_translation_error_m: float
    mean_rotation_error_deg: float
    max_translation_error_m: float
    max_rotation_error_deg: float


class EyeToHandCalibrator:
    def __init__(self, method: str = "nonlinear_least_squares"):
        self.method = method

    def solve(self, samples: list[dict[str, Any]]) -> EyeToHandCalibrationResult:
        if len(samples) < 4:
            raise ValueError("At least 4 samples are required for eye-to-hand calibration")

        base_ee_list = [matrix_from_dict(sample["T_base_ee"]) for sample in samples]
        camera_target_list = [matrix_from_dict(sample["T_camera_target"]) for sample in samples]

        initial_T_ee_target = identity_matrix()
        initial_T_base_camera = average_transforms(
            [compose_transforms(base_ee, initial_T_ee_target, invert_transform(camera_target))
             for base_ee, camera_target in zip(base_ee_list, camera_target_list)]
        )

        x0 = self._pack_parameters(initial_T_base_camera, initial_T_ee_target)
        result = least_squares(
            self._residuals,
            x0,
            method="trf",
            loss="soft_l1",
            args=(base_ee_list, camera_target_list),
            max_nfev=500,
        )
        if not result.success:
            raise RuntimeError(f"Calibration solver failed: {result.message}")

        T_base_camera, T_ee_target = self._unpack_parameters(result.x)
        translation_errors: list[float] = []
        rotation_errors: list[float] = []
        for base_ee, camera_target in zip(base_ee_list, camera_target_list):
            lhs = compose_transforms(T_base_camera, camera_target)
            rhs = compose_transforms(base_ee, T_ee_target)
            translation_error, rotation_error = relative_transform_error(lhs, rhs)
            translation_errors.append(translation_error)
            rotation_errors.append(rotation_error)

        return EyeToHandCalibrationResult(
            T_base_camera=T_base_camera,
            T_ee_target=T_ee_target,
            num_samples_used=len(samples),
            mean_translation_error_m=float(np.mean(translation_errors)),
            mean_rotation_error_deg=float(np.mean(rotation_errors)),
            max_translation_error_m=float(np.max(translation_errors)),
            max_rotation_error_deg=float(np.max(rotation_errors)),
        )

    def save_result(
        self,
        output_path: Path,
        metadata: dict[str, Any],
        result: EyeToHandCalibrationResult,
    ) -> None:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "calibration": {
                "type": "eye_to_hand",
                "camera_name": metadata["session"]["camera_name"],
                "camera_frame": metadata["session"]["camera_frame"],
                "robot_base_frame": metadata["session"]["base_frame"],
                "ee_frame": metadata["session"]["ee_frame"],
                "T_base_camera": matrix_to_dict(result.T_base_camera),
                "T_ee_target": matrix_to_dict(result.T_ee_target),
            },
            "quality": {
                "num_samples_used": result.num_samples_used,
                "reprojection_error_px": None,
                "validation_error_m": result.mean_translation_error_m,
                "mean_rotation_error_deg": result.mean_rotation_error_deg,
                "max_translation_error_m": result.max_translation_error_m,
                "max_rotation_error_deg": result.max_rotation_error_deg,
                "solved_at": metadata.get("runtime", {}).get("solved_at"),
            },
            "depth": metadata.get("depth", {}),
            "runtime": metadata.get("runtime", {}),
            "camera": metadata.get("session", {}),
            "camera_intrinsics": metadata.get("camera_intrinsics", {}),
        }
        output_path.write_text(yaml.safe_dump(payload, allow_unicode=True, sort_keys=False), encoding="utf-8")

    @staticmethod
    def load_session(session_dir: Path) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        metadata_path = session_dir / "metadata.yaml"
        samples_path = session_dir / "samples.jsonl"
        if not metadata_path.exists():
            raise FileNotFoundError(f"Missing metadata file: {metadata_path}")
        if not samples_path.exists():
            raise FileNotFoundError(f"Missing samples file: {samples_path}")

        metadata = yaml.safe_load(metadata_path.read_text(encoding="utf-8")) or {}
        samples = [
            json.loads(line)
            for line in samples_path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        return metadata, samples

    @staticmethod
    def _pack_parameters(T_base_camera: np.ndarray, T_ee_target: np.ndarray) -> np.ndarray:
        return np.concatenate(
            [
                T_base_camera[:3, 3],
                Rotation.from_matrix(T_base_camera[:3, :3]).as_rotvec(),
                T_ee_target[:3, 3],
                Rotation.from_matrix(T_ee_target[:3, :3]).as_rotvec(),
            ]
        )

    @staticmethod
    def _unpack_parameters(parameters: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        T_base_camera = identity_matrix()
        T_base_camera[:3, 3] = parameters[0:3]
        T_base_camera[:3, :3] = Rotation.from_rotvec(parameters[3:6]).as_matrix()

        T_ee_target = identity_matrix()
        T_ee_target[:3, 3] = parameters[6:9]
        T_ee_target[:3, :3] = Rotation.from_rotvec(parameters[9:12]).as_matrix()
        return T_base_camera, T_ee_target

    @classmethod
    def _residuals(
        cls,
        parameters: np.ndarray,
        base_ee_list: list[np.ndarray],
        camera_target_list: list[np.ndarray],
    ) -> np.ndarray:
        T_base_camera, T_ee_target = cls._unpack_parameters(parameters)
        residuals: list[float] = []
        for base_ee, camera_target in zip(base_ee_list, camera_target_list):
            lhs = compose_transforms(T_base_camera, camera_target)
            rhs = compose_transforms(base_ee, T_ee_target)
            delta = invert_transform(lhs) @ rhs
            residuals.extend(delta[:3, 3].tolist())
            residuals.extend(Rotation.from_matrix(delta[:3, :3]).as_rotvec().tolist())
        return np.asarray(residuals, dtype=np.float64)
