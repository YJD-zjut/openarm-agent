from __future__ import annotations

from pathlib import Path

import yaml

from alignment.local_visual_servo import VisualServoConfig, pixel_error_to_tcp_delta


class AlignConnectorsExecutor:
    name = "local_visual_servo_align"

    def __init__(self, repo_root: Path):
        self.repo_root = Path(repo_root)

    def execute(self, runtime, skill_name: str, skill_args: dict) -> dict:
        if runtime.get("mode") == "mock" or runtime.get("dry_run"):
            return {
                "control_result": {
                    "success": True,
                    "executor": self.name,
                    "mode": "mock_local_visual_servo" if runtime.get("mode") == "mock" else "dry_run_local_visual_servo",
                    "delta_tcp_m": [0.0, 0.0, 0.0],
                    "delta_yaw_rad": 0.0,
                },
                "vision_result": {
                    "success": True,
                    "mode": "mock_local_visual_servo" if runtime.get("mode") == "mock" else "dry_run_local_visual_servo",
                },
            }
        cfg_path = self.repo_root / "config" / "local_alignment.yaml"
        cfg = yaml.safe_load(cfg_path.read_text(encoding="utf-8")) or {}
        mapping = cfg.get("pixel_tcp_mapping") or {}
        if not mapping.get("valid", False):
            return {
                "control_result": {
                    "success": False,
                    "executor": self.name,
                    "failure_type": "pixel_tcp_mapping_invalid",
                    "reason": "Pixel-to-TCP mapping is not calibrated yet.",
                },
                "vision_result": {
                    "success": False,
                    "failure_type": "pixel_tcp_mapping_invalid",
                },
            }
        alignment = cfg.get("alignment") or {}
        error_px = skill_args.get("error_delta_px")
        if error_px is None:
            return {
                "control_result": {"success": False, "executor": self.name, "failure_type": "missing_pixel_error"},
                "vision_result": {"success": False, "failure_type": "missing_pixel_error"},
            }
        delta = pixel_error_to_tcp_delta(
            error_px,
            mapping["J_pinv_m_per_px"],
            skill_args.get("accumulated_delta_m"),
            VisualServoConfig(
                gain=float(alignment.get("gain", 0.5)),
                max_step_m=float(alignment.get("max_step_m", 0.0008)),
                max_total_offset_m=float(alignment.get("max_total_offset_m", 0.004)),
            ),
        )
        return {
            "control_result": {
                "success": False,
                "executor": self.name,
                "mode": "bounded_delta_ready",
                "delta_tcp_m": [delta[0], delta[1], 0.0],
                "reason": "Motion output remains disabled until real local-servo validation is enabled.",
            },
            "vision_result": {"success": True, "mapping": mapping, "error_delta_px": error_px},
        }
