from __future__ import annotations

from pathlib import Path
import subprocess

import yaml


class ScriptedAirAssemblyBase:
    config_name = "air_bimanual_assembly.yaml"

    def __init__(self, repo_root: Path):
        self.repo_root = Path(repo_root)

    def _load_cfg(self) -> dict:
        path = self.repo_root / "config" / self.config_name
        return yaml.safe_load(path.read_text(encoding="utf-8"))["air_bimanual_assembly"]

    def _is_safe_stub(self, runtime: dict) -> bool:
        return runtime.get("mode") != "real" or bool(runtime.get("dry_run", False))

    def _not_ready_result(self, arm: str, skill_name: str, reason: str) -> dict:
        return {
            "control_result": {
                "success": False,
                "arm": arm,
                "executor": self.name,
                "reason": reason,
            },
            "vision_result": {
                "success": False,
                "executor": self.name,
                "reason": reason,
            },
        }

    def _load_teaching_joints(self, point_name: str) -> list[float]:
        path = self.repo_root / "config" / "teaching_points.yaml"
        payload = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        spec = payload.get("teaching_points", {}).get("points", {}).get(point_name)
        if not spec:
            raise KeyError(f"Teaching point not found: {point_name}")
        joints = spec.get("joints_rad", {})
        return [float(joints[f"joint_{idx}"]) for idx in range(1, 8)]

    def _execute_teaching_point(self, arm: str, point_name: str, cfg: dict) -> dict:
        traj_cfg = cfg.get("trajectory_execution", {})
        point_cfg = (traj_cfg.get("points") or {}).get(point_name, {})
        duration = float(point_cfg.get("duration_sec", 25.0))
        steps = int(point_cfg.get("steps", traj_cfg.get("default_steps", 120)))
        start_hold = float(point_cfg.get("start_hold_sec", traj_cfg.get("default_start_hold_sec", 2.0)))
        joints = self._load_teaching_joints(point_name)
        script = self.repo_root / traj_cfg.get("script", "scripts/send_trajectory_joint_target.py")
        cmd = [
            "python3",
            str(script),
            "--arm-side",
            arm,
            "--joints",
            *[f"{value:.12f}" for value in joints],
            "--duration",
            f"{duration:.2f}",
            "--start-hold",
            f"{start_hold:.2f}",
            "--steps",
            str(steps),
        ]
        completed = subprocess.run(
            ["bash", "-lc", "source /home/yjd/openarm_ws/scripts/activate_openarm_ws.sh >/dev/null && " + " ".join(cmd)],
            cwd=self.repo_root,
            capture_output=True,
            text=True,
            check=False,
        )
        return {
            "success": completed.returncode == 0,
            "arm": arm,
            "teaching_point": point_name,
            "duration_sec": duration,
            "steps": steps,
            "returncode": completed.returncode,
            "stdout_tail": "\n".join((completed.stdout or "").splitlines()[-20:]),
            "stderr_tail": "\n".join((completed.stderr or "").splitlines()[-20:]),
        }


class ScriptedAirTargetGraspExecutor(ScriptedAirAssemblyBase):
    name = "scripted_air_target_grasp"

    def execute(self, runtime, skill_name: str, skill_args: dict) -> dict:
        cfg = self._load_cfg()
        arm = skill_args.get("arm", cfg["fixture"]["fixed_arm"])
        target_block = skill_args["target_block"]
        if not self._is_safe_stub(runtime):
            return self._not_ready_result(
                arm,
                skill_name,
                "Left-arm target grasp is not implemented for real execution yet. Record left grasp templates first.",
            )
        return {
            "control_result": {
                "success": True,
                "arm": arm,
                "target_block": target_block,
                "executor": self.name,
                "dry_run": runtime.get("dry_run", False),
            },
            "vision_result": {
                "success": True,
                "target_block": target_block,
                "mode": "air_bimanual_fixture_grasp_stub",
            },
        }


class ScriptedAirFixtureMoveExecutor(ScriptedAirAssemblyBase):
    name = "scripted_air_fixture_move"

    def execute(self, runtime, skill_name: str, skill_args: dict) -> dict:
        cfg = self._load_cfg()
        arm = skill_args.get("arm", cfg["fixture"]["fixed_arm"])
        point_name = cfg["fixture"]["target_fixture_point"]
        if not self._is_safe_stub(runtime):
            result = self._execute_teaching_point(arm, point_name, cfg)
            return {
                "control_result": {"executor": self.name, "target_block": skill_args["target_block"], **result},
                "vision_result": None,
            }
        return {
            "control_result": {
                "success": True,
                "arm": arm,
                "target_block": skill_args["target_block"],
                "teaching_point": point_name,
                "executor": self.name,
            },
            "vision_result": None,
        }


class ScriptedAirPreInsertMoveExecutor(ScriptedAirAssemblyBase):
    name = "scripted_air_pre_insert_move"

    def execute(self, runtime, skill_name: str, skill_args: dict) -> dict:
        cfg = self._load_cfg()
        arm = skill_args.get("arm", cfg["fixture"]["moving_arm"])
        point_name = cfg["fixture"]["source_pre_insert_point"]
        if not self._is_safe_stub(runtime):
            result = self._execute_teaching_point(arm, point_name, cfg)
            return {
                "control_result": {
                    "executor": self.name,
                    "source_block": skill_args["source_block"],
                    "target_block": skill_args["target_block"],
                    **result,
                },
                "vision_result": None,
            }
        return {
            "control_result": {
                "success": True,
                "arm": arm,
                "source_block": skill_args["source_block"],
                "target_block": skill_args["target_block"],
                "teaching_point": point_name,
                "executor": self.name,
            },
            "vision_result": None,
        }


class ScriptedAirAlignInsertExecutor(ScriptedAirAssemblyBase):
    name = "scripted_air_align_insert"

    def execute(self, runtime, skill_name: str, skill_args: dict) -> dict:
        cfg = self._load_cfg()
        arm = skill_args.get("arm", cfg["fixture"]["moving_arm"])
        search_cfg = cfg["local_insert_search"]
        if not self._is_safe_stub(runtime):
            point_name = cfg["fixture"]["source_insert_point"]
            result = self._execute_teaching_point(arm, point_name, cfg)
            return {
                "control_result": {
                    "executor": self.name,
                    "source_block": skill_args["source_block"],
                    "target_block": skill_args["target_block"],
                    "fixture_arm": skill_args.get("fixture_arm", cfg["fixture"]["fixed_arm"]),
                    "mode": "single_insert_template",
                    **result,
                },
                "vision_result": {
                    "success": bool(result["success"]),
                    "mode": "single_insert_template",
                },
            }
        return {
            "control_result": {
                "success": True,
                "arm": arm,
                "source_block": skill_args["source_block"],
                "target_block": skill_args["target_block"],
                "fixture_arm": skill_args.get("fixture_arm", cfg["fixture"]["fixed_arm"]),
                "executor": self.name,
                "planned_attempts": int(search_cfg.get("max_attempts", 0)),
                "step_xy_m": float(search_cfg.get("step_xy_m", 0.0)),
                "step_yaw_rad": float(search_cfg.get("step_yaw_rad", 0.0)),
            },
            "vision_result": {
                "success": True,
                "mode": "planned_air_insert_search_stub",
                "search_order": search_cfg.get("search_order", []),
            },
        }
