from __future__ import annotations

from dataclasses import dataclass


@dataclass
class SkillNode:
    name: str
    executor: str
    evaluator: str
    preconditions: list[str]
    postconditions: list[str]
    next_skills: list[str]
