from __future__ import annotations


class ScriptedLiftExecutor:
    name = "scripted_lift"

    def execute(self, runtime, skill_name: str, skill_args: dict) -> dict:
        arm = skill_args.get("arm", runtime["dual_arm_config"]["arms"].get("active_manipulation_arm", "right"))
        block = runtime["scene_state"][skill_args["source_block"]]
        target_xy = block["world_xy"]
        if target_xy is None:
            raise ValueError(f"No world_xy available for lift target {skill_args['source_block']}")
        if runtime["mode"] == "real" and not runtime.get("dry_run", False):
            runtime["arm_manager"].move_to_pose_xyz(
                arm,
                float(target_xy[0]),
                float(target_xy[1]),
                runtime["robot_config"].get("lift_z", 0.22),
                note="stage4 lift block",
            )
        return {
            "control_result": {
                "success": True,
                "arm": arm,
                "target_xy": list(target_xy),
                "target_z": runtime["robot_config"].get("lift_z", 0.22),
            },
            "vision_result": None,
        }
