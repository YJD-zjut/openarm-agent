from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class AssemblyConnectionGoal:
    source_block: str
    source_connector: str
    target_block: str
    target_connector: str

    def to_dict(self) -> dict[str, str]:
        return {
            "source_block": self.source_block,
            "source_connector": self.source_connector,
            "target_block": self.target_block,
            "target_connector": self.target_connector,
        }


@dataclass(frozen=True)
class AssemblyTaskGoal:
    task_type: str
    root_block: str
    connections: list[AssemblyConnectionGoal] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "task_type": self.task_type,
            "root_block": self.root_block,
            "connections": [connection.to_dict() for connection in self.connections],
        }


def parse_assembly_task(instruction: str) -> AssemblyTaskGoal:
    """Rule fallback for assembly-level planning.

    This is the deterministic local fallback for VLM planning. A real VLM can
    return the same schema without changing downstream Assembly Graph logic.
    """
    normalized = instruction.strip().lower()
    if (
        "l子装配" in normalized
        or "l 子装配" in normalized
        or "子装配体l" in normalized
        or "子装配 l" in normalized
        or "l-shape" in normalized
        or "l shape" in normalized
    ):
        return AssemblyTaskGoal(
            task_type="l_subassembly",
            root_block="B",
            connections=[
                AssemblyConnectionGoal("C", "bottom_hole", "B", "peg"),
                AssemblyConnectionGoal("D", "peg", "B", "right_hole"),
            ],
        )
    if "十字" in instruction or "cross" in normalized:
        return AssemblyTaskGoal(
            task_type="cross",
            root_block="B",
            connections=[
                AssemblyConnectionGoal("C", "bottom_hole", "B", "peg"),
                AssemblyConnectionGoal("A", "peg", "B", "left_hole"),
                AssemblyConnectionGoal("D", "peg", "B", "right_hole"),
                AssemblyConnectionGoal("E", "peg", "B", "bottom_hole"),
            ],
        )
    raise ValueError(f"Unsupported assembly task instruction: {instruction}")
