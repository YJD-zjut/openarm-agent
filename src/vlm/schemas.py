from __future__ import annotations

from dataclasses import asdict, dataclass, field


@dataclass
class RelationSpec:
    relation: str
    upper: str
    lower: str


@dataclass
class SuggestedStep:
    action: str
    source: str
    target: str


@dataclass
class AssemblyGoalGraph:
    task_type: str
    objects: list[str]
    relations: list[RelationSpec] = field(default_factory=list)
    suggested_steps: list[SuggestedStep] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, payload: dict) -> "AssemblyGoalGraph":
        return cls(
            task_type=payload["task_type"],
            objects=list(payload.get("objects", [])),
            relations=[RelationSpec(**item) for item in payload.get("relations", [])],
            suggested_steps=[SuggestedStep(**item) for item in payload.get("suggested_steps", [])],
        )

