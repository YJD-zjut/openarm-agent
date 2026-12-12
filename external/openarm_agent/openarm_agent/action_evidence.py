"""Independent artifact requirements. No task state or successor selection."""
from .schemas import Skill

REQUIRED = {
    "move_to_observation_pose": ("observation_reference_available",),
    "prepare_grasp": ("local_target_visible",),
    "approach": ("current_geometry_ready", "path_reviewed"),
    "visual_align": ("actual_state_fresh", "correction_target_reviewed"),
    "grasp": ("actual_state_fresh", "physical_jaw_placement_supported"),
    "lift": ("grasp_candidate", "lift_path_reviewed"),
    "retreat_for_observation": ("recovery_requested", "actual_state_fresh", "retreat_path_reviewed"),
}

def supports(skill, facts):
    if skill not in REQUIRED or not isinstance(facts, dict):
        return False
    if skill == "retreat_for_observation" and facts.get("closure_state") != "open":
        return False
    return all(facts.get(key) is True for key in REQUIRED[skill])


def proposals(facts):
    # Informational only. Execution checks the actual artifact and parent.
    yield from (Skill.OBSERVE_GLOBAL, Skill.OBSERVE_LOCAL, Skill.STOP)
    for name in REQUIRED:
        if supports(name, facts):
            yield Skill(name)


def grasp_admission(*, revision, readiness, closure_state):
    """Check grasp prerequisites independently of the model's proposed skill."""
    if closure_state in ("issued", "contact_candidate", "confirmed"):
        return False, "closure_already_issued"
    if closure_state != "open":
        return False, "closure_state_unconfirmed"
    if not revision or readiness.get("revision") != revision:
        return False, "grasp_readiness_revision_mismatch"
    if readiness.get("two_jaw_geometry_verified") is not True:
        return False, "two_jaw_geometry_unverified"
    if readiness.get("ready_to_close") is not True:
        return False, "not_in_closing_region"
    return True, None
