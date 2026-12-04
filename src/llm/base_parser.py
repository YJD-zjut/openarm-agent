from __future__ import annotations

from abc import ABC, abstractmethod


class BaseTaskParser(ABC):
    @abstractmethod
    def parse(self, instruction: str) -> dict:
        raise NotImplementedError
