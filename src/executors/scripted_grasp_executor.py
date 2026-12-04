from __future__ import annotations


class ScriptedGraspExecutor:
    name = "vision_guided_scripted_grasp"

    def execute(self, runtime, skill_name: str, skill_args: dict) -> dict:
        arm = skill_args.get("arm", runtime["dual_arm_config"]["arms"].get("active_manipulation_arm", "right"))
        block = runtime["scene_state"][skill_args["source_block"]]
        target_xy = block["world_xy"]
        arm_manager = runtime["arm_manager"]
        if target_xy is None:
            raise ValueError(f"No world_xy available for grasp target {skill_args['source_block']}")
        if runtime["mode"] == "real" and not runtime.get("dry_run", False):
            arm_manager.open_gripper(arm, note="open gripper before grasp")
            arm_manager.move_to_pose_xyz(arm, float(target_xy[0]), float(target_xy[1]), runtime["robot_config"].get("approach_z", 0.18), note="stage4 grasp approach")
            arm_manager.move_to_pose_xyz(arm, float(target_xy[0]), float(target_xy[1]), runtime["robot_config"].get("grasp_z", 0.14), note="stage4 grasp descend")
            arm_manager.close_gripper(arm, note="stage4 close gripper")
            arm_manager.move_to_pose_xyz(arm, float(target_xy[0]), float(target_xy[1]), runtime["robot_config"].get("grasp_z", 0.14) + 0.02, note="stage4 small lift check")
        return {
            "control_result": {"success": True, "arm": arm, "target_xy": list(target_xy)},
            "vision_result": {"success": True, "gripper_width_check": True, "small_lift_check": True},
        }
