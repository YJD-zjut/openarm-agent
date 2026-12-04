from __future__ import annotations

from abc import ABC, abstractmethod


class BaseBlockDetector(ABC):
    detector_name = "base_block_detector"

    @abstractmethod
    def detect_blocks(self, required_objects: list[str]) -> dict[str, dict]:
        raise NotImplementedError
