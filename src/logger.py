from __future__ import annotations

import json
import logging
from copy import deepcopy
from dataclasses import asdict, is_dataclass
from datetime import datetime
from pathlib import Path
from typing import Any


def setup_logger() -> logging.Logger:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s | %(message)s")
    return logging.getLogger("openarm_skill_graph_demo")


class RunLogger:
    def __init__(self, repo_root: Path, enabled: bool = True):
        self.repo_root = Path(repo_root)
        self.enabled = enabled
        self.logs_dir = self.repo_root / "logs"
        self.runs_dir = self.logs_dir / "runs"
        self.latest_path = self.logs_dir / "latest_run.json"
        self.run_data: dict[str, Any] = {}
        self._skill_trace: list[dict[str, Any]] = []
        self._skill_plan_map: dict[str, dict[str, Any]] = {}
        self._started_at: datetime | None = None
        self._current_skill_index: int | None = None

    def start_run(self, config: dict[str, Any]) -> None:
        self._started_at = datetime.now()
        started_at_unix = self._started_at.timestamp()
        run_id = self._started_at.strftime("%Y%m%d_%H%M%S_%f")
        timestamp = self._started_at.isoformat(timespec="milliseconds")
        self.run_data = {
            "run_id": run_id,
            "run_file_label": config.get("run_file_label"),
            "timestamp": timestamp,
            "timestamp_unix": round(started_at_unix, 6),
            "instruction": config["instruction"],
            "mode": config["mode"],
            "dry_run": bool(config.get("dry_run", False)),
            "manual_confirm": bool(config.get("manual_confirm", False)),
            "parser_type": config["parser_type"],
            "parsed_task": None,
            "skill_plan": [],
            "skill_trace": self._skill_trace,
            "result": {
                "task_success": False,
                "failed_skill": None,
                "failed_condition": None,
                "failure_type": None,
                "error": None,
                "suggested_repair": None,
            },
            "total_duration_sec": None,
        }

    def set_field(self, key: str, value: Any) -> None:
        self.run_data[key] = self._serialize(value)

    def update_result(self, **kwargs: Any) -> None:
        result = self.run_data.setdefault("result", {})
        for key, value in kwargs.items():
            result[key] = self._serialize(value)

    def log_parsed_task(self, parsed_task: dict[str, Any]) -> None:
        self.run_data["parsed_task"] = self._serialize(parsed_task)

    def log_skill_plan(self, skill_plan: list[dict[str, Any]]) -> None:
        serialized = self._serialize(skill_plan)
        self.run_data["skill_plan"] = serialized
        self._skill_plan_map = {item["skill"]: item for item in serialized}

    def log_skill_start(
        self,
        skill_name: str,
        executor_name: str,
        target_pose: Any = None,
    ) -> None:
        now = datetime.now()
        now_unix = now.timestamp()
        plan_meta = self._skill_plan_map.get(skill_name, {})
        entry = {
            "skill": skill_name,
            "executor": executor_name,
            "status": "running",
            "target_pose": self._serialize(target_pose),
            "preconditions": deepcopy(plan_meta.get("preconditions", [])),
            "postconditions": deepcopy(plan_meta.get("postconditions", [])),
            "start_time": now.isoformat(timespec="milliseconds"),
            "start_time_unix": round(now_unix, 6),
            "end_time": None,
            "end_time_unix": None,
            "duration_sec": None,
            "error": None,
        }
        self._skill_trace.append(entry)
        self._current_skill_index = len(self._skill_trace) - 1

    def log_skill_end(
        self,
        skill_name: str,
        status: str,
        postconditions: list[str] | None = None,
        error: str | None = None,
    ) -> None:
        idx = self._find_skill_index(skill_name)
        entry = self._skill_trace[idx]
        end_time = datetime.now()
        end_time_unix = end_time.timestamp()
        start_time_unix = entry["start_time_unix"]
        entry["status"] = status
        entry["end_time"] = end_time.isoformat(timespec="milliseconds")
        entry["end_time_unix"] = round(end_time_unix, 6)
        entry["duration_sec"] = round(end_time_unix - start_time_unix, 6)
        if postconditions is not None:
            entry["postconditions"] = self._serialize(postconditions)
        entry["error"] = error

    def update_skill_trace(self, skill_name: str, **fields: Any) -> None:
        idx = self._find_skill_index(skill_name)
        entry = self._skill_trace[idx]
        for key, value in fields.items():
            entry[key] = self._serialize(value)

    def finish_run(
        self,
        task_success: bool,
        failed_skill: str | None = None,
        failed_condition: str | None = None,
        failure_type: str | None = None,
        error: str | None = None,
        suggested_repair: str | None = None,
    ) -> None:
        finished_at = datetime.now()
        total = 0.0
        if self._started_at is not None:
            total = round(finished_at.timestamp() - self._started_at.timestamp(), 6)
        self.run_data["result"] = {
            "task_success": task_success,
            "failed_skill": failed_skill,
            "failed_condition": failed_condition,
            "failure_type": failure_type,
            "error": error,
            "suggested_repair": suggested_repair,
        }
        self.run_data["total_duration_sec"] = total

    def save(self) -> Path | None:
        if not self.enabled:
            return None
        self.runs_dir.mkdir(parents=True, exist_ok=True)
        self.logs_dir.mkdir(parents=True, exist_ok=True)
        task_type = self.run_data.get("run_file_label") or "unknown_task"
        parsed = self.run_data.get("parsed_task")
        if task_type == "unknown_task" and isinstance(parsed, dict):
            task_type = parsed.get("task_type", task_type)
        file_path = self.runs_dir / f"{self.run_data['run_id']}_{task_type}.json"
        content = json.dumps(self.run_data, ensure_ascii=False, indent=2)
        file_path.write_text(content + "\n", encoding="utf-8")
        self.latest_path.write_text(content + "\n", encoding="utf-8")
        return file_path

    def _find_skill_index(self, skill_name: str) -> int:
        for idx in range(len(self._skill_trace) - 1, -1, -1):
            if self._skill_trace[idx]["skill"] == skill_name:
                return idx
        raise KeyError(f"Skill {skill_name} was not started")

    def _serialize(self, value: Any) -> Any:
        if value is None:
            return None
        if is_dataclass(value):
            return {k: self._serialize(v) for k, v in asdict(value).items()}
        if isinstance(value, dict):
            return {str(k): self._serialize(v) for k, v in value.items()}
        if isinstance(value, (list, tuple, set)):
            return [self._serialize(v) for v in value]
        return value
