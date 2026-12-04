from __future__ import annotations

from pathlib import Path
import json


class SkillTrajectoryRecorder:
    def __init__(self):
        self.records: list[dict] = []

    def record(self, skill_name: str, payload: dict) -> None:
        self.records.append({"skill": skill_name, **payload})

    def save(self, path: str | Path) -> None:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(self.records, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
