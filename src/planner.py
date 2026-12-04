from __future__ import annotations


class SkillGraphPlanner:
    def __init__(self, templates: dict, graph: dict):
        self.templates = templates
        self.graph = graph

    def plan(self, task_type: str) -> list[str]:
        try:
            return list(self.templates["task_templates"][task_type]["skill_sequence"])
        except KeyError as exc:
            raise ValueError(f"Unknown task_type: {task_type}") from exc
