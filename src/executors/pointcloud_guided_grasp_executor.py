from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path


class PointcloudGuidedGraspExecutor:
    name = "pointcloud_guided_grasp"

    def __init__(self, repo_root: Path, config: dict | None = None):
        self.repo_root = Path(repo_root)
        self.config = config or {}
        self.script = self.repo_root / "scripts" / "run_pointcloud_guided_grasp.py"

    def execute(self, runtime, skill_name: str, skill_args: dict) -> dict:
        arm = skill_args.get("arm", runtime["dual_arm_config"]["arms"].get("active_manipulation_arm", "right"))
        block = skill_args.get("source_block") or skill_args.get("block") or skill_args.get("object") or "red_block"
        dry_run = bool(runtime.get("dry_run", True))
        execute_real = bool(runtime.get("mode") == "real" and not dry_run)

        if dry_run or runtime.get("mode") != "real":
            return self._mock_result(arm, block, dry_run=dry_run)

        cmd = self._build_command(arm=arm, block=block, execute_real=execute_real)
        completed = subprocess.run(
            cmd,
            cwd=self.repo_root,
            text=True,
            capture_output=True,
            check=False,
        )
        trial_log = self._extract_trial_log(completed.stdout, completed.stderr)
        trial = self._load_trial(trial_log)
        success = completed.returncode == 0 and (trial.get("status") in {None, "success"} if trial else True)
        return self._real_result(
            arm=arm,
            block=block,
            command=cmd,
            completed=completed,
            trial_log=trial_log,
            trial=trial,
            success=success,
        )

    def _mock_result(self, arm: str, block: str, dry_run: bool) -> dict:
        return {
            "control_result": {
                "success": True,
                "arm": arm,
                "block": block,
                "executor": self.name,
                "dry_run": dry_run,
                "mode": "mock_pointcloud_guided_grasp",
            },
            "vision_result": {
                "success": True,
                "block": block,
                "executor": self.name,
                "dry_run": dry_run,
                "note": "Pointcloud-guided grasp skipped in mock/dry-run mode.",
            },
        }

    def _build_command(self, *, arm: str, block: str, execute_real: bool) -> list[str]:
        python_bin = str(self.config.get("python_bin") or "/home/yjd/miniforge3/envs/lerobot-py312/bin/python")
        target_link = self.config.get("target_link") or ("openarm_right_hand_tcp" if arm == "right" else "openarm_left_hand_tcp")
        cmd = [
            python_bin,
            str(self.script),
            "--block",
            block,
            "--arm-side",
            arm,
            "--target-link",
            str(target_link),
            "--max-xy-offset",
            f"{float(self.config.get('max_xy_offset', 0.07)):.4f}",
            "--max-z-offset",
            f"{float(self.config.get('max_z_offset', 0.020)):.4f}",
            "--execution-mode",
            str(self.config.get("execution_mode", "stream")),
            "--verify-joint-tolerance-deg",
            f"{float(self.config.get('verify_joint_tolerance_deg', 8.0)):.2f}",
            "--target-bias-x",
            f"{float(self.config.get('target_bias_x', 0.0)):.4f}",
            "--target-bias-y",
            f"{float(self.config.get('target_bias_y', 0.0)):.4f}",
            "--target-bias-z",
            f"{float(self.config.get('target_bias_z', 0.0)):.4f}",
            "--trial-note",
            str(self.config.get("trial_note", "stage4_skill_graph_pointcloud_grasp")),
            "--no-manual-confirm",
        ]
        if bool(self.config.get("skip_table_scene", True)):
            cmd.append("--skip-table-scene")
        if bool(self.config.get("redetect_after_high", False)):
            cmd.append("--redetect-after-high")
        else:
            cmd.append("--no-redetect-after-high")
        if bool(self.config.get("align_high_xy_to_pregrasp", True)):
            cmd.append("--align-high-xy-to-pregrasp")
        else:
            cmd.append("--no-align-high-xy-to-pregrasp")
        if execute_real:
            cmd.append("--execute-real")
        else:
            cmd.append("--dry-run")
        return cmd

    def _extract_trial_log(self, stdout: str, stderr: str) -> str | None:
        combined = "\n".join([stdout or "", stderr or ""])
        matches = re.findall(r"trial log:\s*(\S+)", combined)
        return matches[-1] if matches else None

    def _load_trial(self, trial_log: str | None) -> dict:
        if not trial_log:
            return {}
        path = Path(trial_log)
        if not path.exists():
            return {}
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return {}

    def _real_result(
        self,
        *,
        arm: str,
        block: str,
        command: list[str],
        completed: subprocess.CompletedProcess[str],
        trial_log: str | None,
        trial: dict,
        success: bool,
    ) -> dict:
        detection = trial.get("initial_detection") or {}
        error = trial.get("error") or {}
        failure_reason = error.get("message") or ("pointcloud_grasp_script_failed" if not success else None)
        return {
            "control_result": {
                "success": success,
                "arm": arm,
                "block": block,
                "executor": self.name,
                "returncode": completed.returncode,
                "trial_log": trial_log,
                "trial_status": trial.get("status"),
                "failure_reason": failure_reason,
            },
            "vision_result": {
                "success": success,
                "block": block,
                "executor": self.name,
                "trial_log": trial_log,
                "xy_shift_cm": detection.get("xy_shift_cm"),
                "max_xy_shift_cm": detection.get("max_xy_shift_cm"),
                "template_shift_cm": detection.get("template_shift_cm"),
            },
            "pointcloud_grasp_result": {
                "trial_log": trial_log,
                "trial_status": trial.get("status"),
                "initial_detection": detection,
                "phases": trial.get("phases", []),
                "command": command,
                "stdout_tail": "\n".join((completed.stdout or "").splitlines()[-20:]),
                "stderr_tail": "\n".join((completed.stderr or "").splitlines()[-20:]),
            },
        }
