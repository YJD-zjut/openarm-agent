from __future__ import annotations

from context import ExecutionContext
from skill_graph import SkillNode
from executors.base_executor import BaseExecutor


class ReplayExecutor(BaseExecutor):
    def execute(self, ctx: ExecutionContext, node: SkillNode) -> None:
        ctx.trace.append(f"replay:{node.name}")
        raise NotImplementedError("Replay executor should call existing LeRobot replay assets later.")
