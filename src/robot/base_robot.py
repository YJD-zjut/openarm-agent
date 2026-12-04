from __future__ import annotations

from abc import ABC, abstractmethod


class BaseRobot(ABC):
    @abstractmethod
    def connect(self) -> None:
        raise NotImplementedError

    @abstractmethod
    def disconnect(self) -> None:
        raise NotImplementedError

    @abstractmethod
    def execute_skill(self, skill_name: str, ctx) -> None:
        raise NotImplementedError

    def describe_skill_target(self, skill_name: str, ctx):
        return None

    def preflight_check(self, dry_run: bool = False):
        return True, None, None
