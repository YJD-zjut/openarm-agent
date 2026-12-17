"""E2 direct state baseline for explicit world-pose tasks in isolated Panda."""
import math

from r01_api import pose, resolve


def direct_next(target, current, *, position_tolerance_m, rotation_tolerance_rad):
    """Return one ordinary proposal or stop based on current confirmed feedback.

    The caller supplies the same explicit goal and scoring tolerances used in
    the model arms. Harness owns authorization, dispatch and effect measurement.
    """
    if target.get("frame") != "world":
        raise ValueError("E2 requires the shared explicit world goal")
    tolerances = (position_tolerance_m, rotation_tolerance_rad)
    if any(type(value) not in (int, float) or not math.isfinite(value) or value < 0
           for value in tolerances):
        raise ValueError("invalid trial tolerance")
    if current.get("status") != "confirmed" or current.get("locked") is not False:
        return {"choice": "stop", "reason": "state_unconfirmed"}
    try:
        resolved = resolve(target, current)
        position_error = math.dist(current["eef"], resolved["xyz"])
        rotation_error = (pose(resolved["quat"]).inv() * pose(current["quat"])).magnitude()
    except ValueError as error:
        return {"choice": "stop", "reason": str(error)}
    evidence = {"state_id": resolved["state_id"], "position_error_m": position_error,
                "rotation_error_rad": float(rotation_error)}
    if position_error <= position_tolerance_m and rotation_error <= rotation_tolerance_rad:
        return {"choice": "stop", "reason": "goal_within_tolerance", "evidence": evidence}
    return {"choice": "propose", "tool": "move", "args": dict(target), "evidence": evidence}
