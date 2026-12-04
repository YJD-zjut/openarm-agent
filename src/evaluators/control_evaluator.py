from __future__ import annotations


class ControlEvaluator:
    def evaluate(self, skill_name: str, executor_result: dict) -> dict:
        return {
            "success": bool(executor_result.get("control_result", {}).get("success", False)),
            "detail": executor_result.get("control_result", {}),
        }

