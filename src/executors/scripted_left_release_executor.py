from __future__ import annotations


class ScriptedLeftReleaseExecutor:
    name = "scripted_left_release"

    def execute(self, runtime, skill_name: str, skill_args: dict) -> dict:
        target = runtime["scene_state"][skill_args["target_block"]]
        arm_manager = runtime["arm_manager"]
        stab_cfg = runtime["dual_arm_config"].get("stabilization", {})
        target_xy = target["world_xy"]
        if target_xy is None:
            raise ValueError(f"No world_xy available for target block {skill_args['target_block']}")
        retreat_z = float(stab_cfg.get("retreat_z", runtime["robot_config"].get("lift_z", 0.22)))
        if runtime["mode"] == "real" and not runtime.get("dry_run", False):
            arm_manager.open_gripper(skill_args["arm"], note="left release target block")
            arm_manager.move_to_pose_xyz(
                skill_args["arm"],
                float(target_xy[0]),
                float(target_xy[1]),
                retreat_z,
                note="left stabilization retreat",
            )
        return {
            "control_result": {
                "success": True,
                "arm": skill_args["arm"],
                "retreat_z": retreat_z,
            },
            "vision_result": None,
        }
