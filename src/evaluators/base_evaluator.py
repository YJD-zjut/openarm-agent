from __future__ import annotations

from abc import ABC, abstractmethod

from context import ExecutionContext
from skill_graph import SkillNode


class BaseEvaluator(ABC):
    @abstractmethod
    def evaluate(self, ctx: ExecutionContext, node: SkillNode) -> bool:
        raise NotImplementedError
