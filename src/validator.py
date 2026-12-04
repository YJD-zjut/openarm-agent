from __future__ import annotations

from context import ExecutionContext
from skill_graph import SkillNode


class SkillValidator:
    def check_preconditions(self, ctx: ExecutionContext, node: SkillNode) -> tuple[bool, str | None]:
        for condition in node.preconditions:
            if not ctx.has(condition):
                return False, condition
        return True, None
