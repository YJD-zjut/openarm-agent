from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class ExecutableSkillStep:
    skill: str
    args: dict
    executor: str


@dataclass
class ValidatedGoalGraph:
    task_type: str
    objects: list[str]
    relations: list[dict] = field(default_factory=list)
    suggested_steps: list[dict] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "task_type": self.task_type,
            "objects": list(self.objects),
            "relations": list(self.relations),
            "suggested_steps": list(self.suggested_steps),
        }

