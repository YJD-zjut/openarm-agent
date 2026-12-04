from __future__ import annotations


class VLMEvaluator:
    def __init__(self, semantic_judge):
        self.semantic_judge = semantic_judge

    def evaluate(self, skill_name: str, skill_args: dict, executor_result: dict) -> dict:
        fallback_success = executor_result.get("control_result", {}).get("success", True)
        return self.semantic_judge.judge(skill_name, skill_args, fallback_success=fallback_success)

