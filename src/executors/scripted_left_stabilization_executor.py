from __future__ import annotations


class ScriptedLeftStabilizationMoveExecutor:
    name = "scripted_left_stabilization_move"

    def execute(self, runtime, skill_name: str, skill_args: dict) -> dict:
        target = runtime["scene_state"][skill_args["target_block"]]
        arm_manager = runtime["arm_manager"]
        stab_cfg = runtime["dual_arm_config"].get("stabilization", {})
        offset_x, offset_y = stab_cfg.get("approach_offset_xy", [-0.03, 0.04])
        target_xy = target["world_xy"]
        if target_xy is None:
            raise ValueError(f"No world_xy available for target block {skill_args['target_block']}")
        move_target = [float(target_xy[0] + offset_x), float(target_xy[1] + offset_y)]
        z = float(stab_cfg.get("stabilization_z", runtime["robot_config"].get("approach_z", 0.18)))
        if runtime["mode"] == "real" and not runtime.get("dry_run", False):
            arm_manager.move_to_pose_xyz(skill_args["arm"], move_target[0], move_target[1], z, note="left stabilization approach")
        return {
            "control_result": {
                "success": True,
                "arm": skill_args["arm"],
                "target_xy": move_target,
                "target_z": z,
            },
            "vision_result": None,
        }


class ScriptedLeftStabilizationExecutor:
    name = "scripted_left_stabilize"

    def execute(self, runtime, skill_name: str, skill_args: dict) -> dict:
        target = runtime["scene_state"][skill_args["target_block"]]
        arm_manager = runtime["arm_manager"]
        stab_cfg = runtime["dual_arm_config"].get("stabilization", {})
        offset_x, offset_y = stab_cfg.get("contact_offset_xy", [-0.01, 0.02])
        target_xy = target["world_xy"]
        if target_xy is None:
            raise ValueError(f"No world_xy available for target block {skill_args['target_block']}")
        move_target = [float(target_xy[0] + offset_x), float(target_xy[1] + offset_y)]
        z = float(stab_cfg.get("stabilization_z", runtime["robot_config"].get("grasp_z", 0.14)))
        if runtime["mode"] == "real" and not runtime.get("dry_run", False):
            arm_manager.move_to_pose_xyz(skill_args["arm"], move_target[0], move_target[1], z, note="left stabilization contact")
        if runtime["mode"] == "real" and not runtime.get("dry_run", False) and stab_cfg.get("use_gripper_hold", True):
            arm_manager.close_gripper(skill_args["arm"], note="left stabilize target block")
        return {
            "control_result": {
                "success": True,
                "arm": skill_args["arm"],
                "target_xy": move_target,
                "target_z": z,
                "gripper_hold": bool(stab_cfg.get("use_gripper_hold", True)),
            },
            "vision_result": {
                "success": True,
                "target_block_visible": bool(target.get("visible", False)),
                "target_block_name": target["name"],
            },
        }
