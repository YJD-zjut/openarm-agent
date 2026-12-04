from __future__ import annotations


class ScriptedMoveExecutor:
    name = "scripted_move"

    def execute(self, runtime, skill_name: str, skill_args: dict) -> dict:
        arm_manager = runtime["arm_manager"]
        arm = skill_args.get("arm", runtime["dual_arm_config"]["arms"].get("active_manipulation_arm", "right"))
        if skill_name == "move_to_source_block":
            block = runtime["scene_state"][skill_args["source_block"]]
            target_xy = block["world_xy"]
            note = f"move {arm} to source {skill_args['source_block']}"
        else:
            block = runtime["scene_state"][skill_args["target_block"]]
            target_xy = block["world_xy"]
            note = f"move {arm} to target {skill_args['target_block']}"

        if target_xy is None:
            raise ValueError(f"No world_xy available for skill {skill_name}")

        if runtime["mode"] == "real" and not runtime.get("dry_run", False):
            arm_manager.move_to_pose_xyz(
                arm,
                float(target_xy[0]),
                float(target_xy[1]),
                runtime["robot_config"].get("approach_z", 0.18),
                note=note,
            )
        return {
            "control_result": {
                "success": True,
                "note": note,
                "arm": arm,
                "target_xy": list(target_xy),
            },
            "vision_result": None,
        }
