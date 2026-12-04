from __future__ import annotations

from context import ExecutionContext
from skill_graph import SkillNode
from executors.base_executor import BaseExecutor


class ACTExecutor(BaseExecutor):
    def execute(self, ctx: ExecutionContext, node: SkillNode) -> None:
        ctx.trace.append(f"act:{node.name}")
        raise NotImplementedError("ACT executor should wrap the existing LeRobot ACT model later.")
