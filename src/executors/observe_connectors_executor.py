from __future__ import annotations

import json
from pathlib import Path


class ObserveConnectorsExecutor:
    name = "manual_connector_observer"

    def __init__(self, repo_root: Path):
        self.repo_root = Path(repo_root)

    def execute(self, runtime, skill_name: str, skill_args: dict) -> dict:
        if runtime.get("mode") == "mock" or runtime.get("dry_run"):
            annotation = {
                "peg_px": [320, 240],
                "socket_px": [322, 241],
                "source_block": skill_args.get("source_block"),
                "target_block": skill_args.get("target_block"),
                "mode": "mock_connector_observation",
            }
            return {
                "control_result": {"success": True, "mode": "observation_only", "executor": self.name},
                "vision_result": {
                    "success": True,
                    "annotation": annotation,
                    "run_id": runtime.get("run_id"),
                    "failure_type": None,
                },
            }
        latest = self.repo_root / "logs" / "latest_run.json"
        if not latest.exists():
            return {
                "control_result": {"success": True, "mode": "observation_only", "executor": self.name},
                "vision_result": {
                    "success": False,
                    "failure_type": "manual_point_missing",
                    "reason": "No local assembly annotation log found. Run scripts/run_local_assembly_window.py first.",
                },
            }
        payload = json.loads(latest.read_text(encoding="utf-8"))
        annotation = payload.get("annotation") or {}
        ready = annotation.get("peg_px") is not None and annotation.get("socket_px") is not None
        return {
            "control_result": {"success": True, "mode": "observation_only", "executor": self.name},
            "vision_result": {
                "success": bool(ready),
                "annotation": annotation,
                "run_id": payload.get("run_id"),
                "failure_type": None if ready else "manual_point_missing",
            },
        }
