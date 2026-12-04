from __future__ import annotations


class LocalAlignmentEvaluator:
    def evaluate(self, executor_result: dict) -> dict:
        vision = executor_result.get("vision_result") or {}
        control = executor_result.get("control_result") or {}
        return {
            "success": bool(vision.get("success", control.get("success", False))),
            "failure_type": vision.get("failure_type") or control.get("failure_type"),
        }
