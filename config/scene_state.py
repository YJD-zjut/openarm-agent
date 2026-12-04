from __future__ import annotations

from dataclasses import asdict, dataclass


@dataclass
class BlockDetection:
    name: str
    visible: bool
    class_name: str
    bbox: list[float]
    pixel_center: list[float]
    world_xy: list[float] | None
    confidence: float
    detector: str

    def to_dict(self) -> dict:
        return asdict(self)
