from __future__ import annotations

from abc import ABC, abstractmethod

from context import ExecutionContext
from skill_graph import SkillNode


class BaseExecutor(ABC):
    @abstractmethod
    def execute(self, ctx: ExecutionContext, node: SkillNode) -> None:
        raise NotImplementedError
