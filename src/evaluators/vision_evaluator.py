from __future__ import annotations


class VisionEvaluator:
    def evaluate(self, skill_name: str, executor_result: dict) -> dict:
        vision_result = executor_result.get("vision_result")
        if vision_result is None:
            return {"success": True, "detail": {"skipped": True}}
        if skill_name == "detect_blocks":
            detections = vision_result.get("detections", {})
            require_world_xy = bool(vision_result.get("require_world_xy", False))
            success = all(
                item.get("visible")
                and item.get("confidence", 0.0) > 0.5
                and (not require_world_xy or item.get("world_xy") is not None)
                for item in detections.values()
            )
            return {"success": success, "detail": vision_result}
        return {"success": bool(vision_result.get("success", True)), "detail": vision_result}
