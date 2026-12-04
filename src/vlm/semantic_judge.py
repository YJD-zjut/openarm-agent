from __future__ import annotations

from vlm.prompts import semantic_judge_prompt


class SemanticJudge:
    def __init__(self, vlm_client):
        self.vlm_client = vlm_client

    def judge(self, skill_name: str, skill_args: dict, fallback_success: bool = True) -> dict:
        fallback = {
            "success": fallback_success,
            "confidence": 0.65 if fallback_success else 0.2,
            "reason": "rule fallback semantic judge",
        }
        raw = self.vlm_client.complete_json(semantic_judge_prompt(skill_name, skill_args), fallback)
        content = raw["content"]
        return {
            "backend": raw.get("backend"),
            "model": raw.get("model"),
            "success": bool(content.get("success", fallback_success)),
            "confidence": float(content.get("confidence", 0.0)),
            "reason": content.get("reason", ""),
        }

