from __future__ import annotations


class ConnectionEvaluator:
    def evaluate(self, manual_label: str | None = None, local_vision_result: dict | None = None) -> dict:
        if manual_label in {"success", "failure"}:
            return {"success": manual_label == "success", "manual_label": manual_label}
        local_vision_result = local_vision_result or {}
        return {
            "success": bool(local_vision_result.get("success", False)),
            "manual_label": manual_label,
            "local_vision_result": local_vision_result,
        }
