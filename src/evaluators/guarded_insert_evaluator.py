from __future__ import annotations


class GuardedInsertEvaluator:
    def evaluate(self, executor_result: dict) -> dict:
        control = executor_result.get("control_result") or {}
        return {
            "success": bool(control.get("success", False)),
            "failure_type": control.get("failure_type"),
        }
