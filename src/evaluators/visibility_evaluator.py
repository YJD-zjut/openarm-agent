from __future__ import annotations

from context import ExecutionContext
from skill_graph import SkillNode
from evaluators.base_evaluator import BaseEvaluator


class VisibilityEvaluator(BaseEvaluator):
    def evaluate(self, ctx: ExecutionContext, node: SkillNode) -> bool:
        return all(ctx.has(cond) for cond in node.postconditions)
