from __future__ import annotations


class ACTAlignPressExecutor:
    name = "act_align_and_press"

    def execute(self, runtime, skill_name: str, skill_args: dict) -> dict:
        return {
            "control_result": {
                "success": False,
                "reason": "ACT align_and_press executor scaffold only; no trained policy configured yet.",
            },
            "vision_result": None,
        }

