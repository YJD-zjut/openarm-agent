from __future__ import annotations

from pathlib import Path

import yaml


class GuardedInsertExecutor:
    name = "guarded_incremental_insert"

    def __init__(self, repo_root: Path):
        self.repo_root = Path(repo_root)

    def execute(self, runtime, skill_name: str, skill_args: dict) -> dict:
        cfg_path = self.repo_root / "config" / "local_alignment.yaml"
        cfg = yaml.safe_load(cfg_path.read_text(encoding="utf-8")) or {}
        insert_cfg = cfg.get("guarded_insert") or {}
        if runtime.get("mode") == "mock":
            return {
                "control_result": {
                    "success": True,
                    "executor": self.name,
                    "mode": "mock_guarded_insert",
                    "insert_depth_m": insert_cfg.get("max_insert_depth_m"),
                },
                "vision_result": {"success": True, "mode": "mock_guarded_insert"},
            }
        if not runtime.get("dry_run", True):
            return {
                "control_result": {
                    "success": False,
                    "executor": self.name,
                    "failure_type": "safety_failure",
                    "reason": "Guarded insert real motion is disabled in MVP-1. Validate lateral correction first.",
                },
                "vision_result": {"success": False, "failure_type": "safety_failure"},
            }
        return {
            "control_result": {
                "success": True,
                "executor": self.name,
                "mode": "dry_run",
                "insert_step_m": insert_cfg.get("insert_step_m"),
                "max_insert_depth_m": insert_cfg.get("max_insert_depth_m"),
            },
            "vision_result": {"success": True, "mode": "dry_run"},
        }
