from __future__ import annotations


def decide(rule_name: str, control_result: dict | None, vision_result: dict | None, vlm_result: dict | None) -> bool:
    control_ok = bool((control_result or {}).get("success", True))
    vision_ok = bool((vision_result or {}).get("success", True))
    vlm_ok = bool((vlm_result or {}).get("success", True))

    if rule_name == "all_required":
        return control_ok and vision_ok and vlm_ok
    if rule_name == "control_and_any_perception":
        return control_ok and (vision_ok or vlm_ok)
    if rule_name == "vlm_only":
        return vlm_ok
    return control_ok and vision_ok and vlm_ok

