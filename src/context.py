from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class ExecutionContext:
    task_type: str
    object_name: str
    target_name: str
    instruction: str = ""
    conditions: set[str] = field(default_factory=set)
    trace: list[str] = field(default_factory=list)
    task_success: bool = False
    failed_skill: str | None = None
    failed_condition: str | None = None
    failure_type: str | None = None
    error_message: str | None = None
    suggested_repair: str | None = None
    object_pose: object | None = None
    target_pose: object | None = None

    def mark(self, *conditions: str) -> None:
        self.conditions.update(conditions)

    def has(self, condition: str) -> bool:
        return condition in self.conditions
