from __future__ import annotations

from context import ExecutionContext
from skill_graph import SkillNode
from executors.base_executor import BaseExecutor


class ScriptedExecutor(BaseExecutor):
    def __init__(self, robot=None):
        self.robot = robot

    def execute(self, ctx: ExecutionContext, node: SkillNode) -> None:
        ctx.trace.append(f"execute:{node.name}")
        if self.robot is not None:
            self.robot.execute_skill(node.name, ctx)
        ctx.mark(*node.postconditions)
        if node.name == "verify_success":
            ctx.task_success = True

    @property
    def name(self) -> str:
        return "scripted_executor"
