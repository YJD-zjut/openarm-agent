from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any


class BaseBlockDetector(ABC):
    detector_name = "base_block_detector"

    @abstractmethod
    def detect_blocks(self, required_objects: list[str], image: Any | None = None) -> dict[str, dict]:
        raise NotImplementedError
