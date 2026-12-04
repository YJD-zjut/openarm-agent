from __future__ import annotations


class ScriptedReleaseExecutor:
    name = "scripted_release"

    def execute(self, runtime, skill_name: str, skill_args: dict) -> dict:
        arm = skill_args.get("arm", runtime["dual_arm_config"]["arms"].get("active_manipulation_arm", "right"))
        target_block = runtime["scene_state"][skill_args["source_block"]]
        target_xy = target_block["world_xy"]
        retreat_z = runtime["robot_config"].get("lift_z", 0.22)
        if target_xy is None:
            raise ValueError(f"No world_xy available for release target {skill_args['source_block']}")
        if runtime["mode"] == "real" and not runtime.get("dry_run", False):
            runtime["arm_manager"].open_gripper(arm, note="stage4 release block")
            runtime["arm_manager"].move_to_pose_xyz(arm, float(target_xy[0]), float(target_xy[1]), retreat_z, note="stage4 release retreat")
        return {
            "control_result": {"success": True, "arm": arm, "retreat_z": retreat_z},
            "vision_result": None,
        }
