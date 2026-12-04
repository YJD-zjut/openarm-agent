from __future__ import annotations

from robot.base_robot import BaseRobot


class MockRobot(BaseRobot):
    def __init__(self):
        self.connected = False

    def connect(self) -> None:
        self.connected = True

    def disconnect(self) -> None:
        self.connected = False

    def execute_skill(self, skill_name: str, ctx) -> None:
        return

    def describe_skill_target(self, skill_name: str, ctx):
        if skill_name in {"move_to_object", "grasp_object", "lift_object"} and ctx.object_pose is not None:
            return {
                "x": getattr(ctx.object_pose, "x", None),
                "y": getattr(ctx.object_pose, "y", None),
                "z": getattr(ctx.object_pose, "z", None),
            }
        if skill_name in {"move_to_target", "place_object"} and ctx.target_pose is not None:
            return {
                "x": getattr(ctx.target_pose, "x", None),
                "y": getattr(ctx.target_pose, "y", None),
                "z": getattr(ctx.target_pose, "z", None),
            }
        return None
