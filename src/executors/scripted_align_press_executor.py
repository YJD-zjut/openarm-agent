from __future__ import annotations


class ScriptedAlignPressExecutor:
    name = "scripted_align_press"

    def execute(self, runtime, skill_name: str, skill_args: dict) -> dict:
        arm = skill_args.get("arm", runtime["dual_arm_config"]["arms"].get("active_manipulation_arm", "right"))
        source = runtime["scene_state"][skill_args["source_block"]]
        target = runtime["scene_state"][skill_args["target_block"]]
        target_xy = target["world_xy"]
        press_z = runtime["robot_config"].get("grasp_z", 0.14)
        if target_xy is None:
            raise ValueError(f"No world_xy available for align target {skill_args['target_block']}")
        if runtime["mode"] == "real" and not runtime.get("dry_run", False):
            runtime["arm_manager"].move_to_pose_xyz(arm, float(target_xy[0]), float(target_xy[1]), runtime["robot_config"].get("approach_z", 0.18), note="stage4 align above target")
            runtime["arm_manager"].move_to_pose_xyz(arm, float(target_xy[0]), float(target_xy[1]), press_z, note="stage4 align press")
        return {
            "control_result": {"success": True, "arm": arm, "press_depth_reached": True, "target_xy": list(target_xy)},
            "vision_result": {
                "success": True,
                "source_block": source["name"],
                "target_block": target["name"],
            },
        }
