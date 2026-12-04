from .schemas import Skill


def available(scene, goal):
    obj = goal["object_id"]
    if goal.keys() == {"object_id"}:
        return [Skill.OBSERVE] if obj in scene.objects else []
    dest = goal["destination_id"]
    if scene.contents.get(obj) == dest:
        return [Skill.VERIFY]
    if not scene.observed:
        return [Skill.OBSERVE]
    if scene.held is None:
        return [Skill.OBSERVE, Skill.APPROACH] + (
            [Skill.GRASP] if scene.approached == obj else [])
    if not scene.lifted:
        return [Skill.LIFT]
    return [Skill.MOVE] + ([Skill.PLACE] if scene.above == dest else [])


def observation_pose_step(*, localization_verified, observation_pose_arrived):
    """Return the only next step in the observation-pose drill."""
    if not localization_verified:
        return "verify_localization"
    if not observation_pose_arrived:
        return "enter_observation_pose"
    return "observe_local"


def validate_approach(observation, revision, delta, now):
    """Gate a TCP-relative approach before building an executable target."""
    from .easg import base_target, blockers

    errors = blockers(observation, revision, delta, now)
    return (None, errors) if errors else (base_target(observation.T_base_tcp, delta), [])


def validate_refreshed_approach(original, refreshed, target_id, delta, now):
    from .easg import base_target, blockers, refresh_blockers

    errors = refresh_blockers(original, refreshed, target_id)
    errors.extend(blockers(refreshed, refreshed.revision, delta, now))
    return (None, errors) if errors else (base_target(refreshed.T_base_tcp, delta), [])


def visual_choices(phase, camera_id, *, prepare_grasp_enabled=False):
    """Admission for the visual task, with observations tied to each phase."""
    if phase == "global" and camera_id == "d415":
        return Skill.MOVE_TO_OBSERVATION_POSE, Skill.OBSERVE_GLOBAL, Skill.STOP
    if phase == "local" and camera_id == "d435":
        choices = (Skill.VISUAL_ALIGN, Skill.OBSERVE_LOCAL, Skill.STOP)
        return (Skill.PREPARE_GRASP, Skill.OBSERVE_GLOBAL, *choices) if prepare_grasp_enabled else choices
    return (Skill.STOP,)


def grasp_recovery(result):
    return Skill.VERIFY if result == "grasp_confirmed" else Skill.OBSERVE_LOCAL


def validate_visual_request(request, snapshot, phase, target_id):
    """Validate phase, observation revision and bounded mock action parameters."""
    from math import hypot, isfinite

    if request.skill not in visual_choices(phase, snapshot.camera_id):
        raise ValueError("visual_precondition_failed")
    if request.expected_revision != snapshot.revision or request.target_id != target_id:
        raise ValueError("visual_revision_or_target_mismatch")
    if request.constraints != {"simulation_only": True}:
        raise ValueError("visual_execution_requires_simulation")
    params = request.parameters
    if request.skill is Skill.MOVE_TO_OBSERVATION_POSE:
        if params != {"pose_id": "e08_right_observation"}:
            raise ValueError("unknown_observation_pose")
    elif request.skill is Skill.VISUAL_ALIGN:
        xyz = params.get("delta_base_m")
        if (params.keys() != {"delta_base_m", "frame_id"}
                or params["frame_id"] != "openarm_body_link0"
                or not isinstance(xyz, list) or len(xyz) != 3
                or any(type(v) not in (float, int) or not isfinite(v) for v in xyz)
                or xyz[2] != 0 or not 0 < hypot(*xyz[:2]) <= .002000001):
            raise ValueError("invalid_visual_delta")
    else:
        raise ValueError("observation_and_stop_are_not_motion_requests")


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


def grasp_cycle_choices(phase, evidence):
    """Phase-specific decisions for the supervised physical grasp session.

    These choices do not grant hardware permission or bypass per-request geometry,
    revision and executor validation. Unknown outcomes require observation.
    """
    if not isinstance(evidence, dict):
        raise ValueError('grasp_cycle_evidence_required')
    observe = (Skill.OBSERVE_GLOBAL, Skill.OBSERVE_LOCAL, Skill.STOP)
    if phase == 'global':
        return ((Skill.MOVE_TO_OBSERVATION_POSE,) + observe
                if evidence.get('global_target_visible') is True else observe)
    if phase == 'local':
        return ((Skill.PREPARE_GRASP,) + observe
                if evidence.get('local_target_visible') is True else observe)
    if phase == 'prepared':
        return ((Skill.APPROACH,) + observe
                if evidence.get('current_geometry_ready') is True
                and evidence.get('path_reviewed') is True else observe)
    if phase in ('approached','aligned') and evidence.get('recovery_requested') is True:
        return ((Skill.RETREAT_FOR_OBSERVATION,) + observe
                if evidence.get('actual_state_fresh') is True and evidence.get('closure_state')=='open'
                and evidence.get('retreat_path_reviewed') is True else observe)
    if phase == 'approached':
        return ((Skill.RETREAT_FOR_OBSERVATION, Skill.VISUAL_ALIGN,) + observe
                if evidence.get('actual_state_fresh') is True
                and evidence.get('correction_target_reviewed') is True else (Skill.RETREAT_FOR_OBSERVATION,*observe))
    if phase == 'aligned':
        return ((Skill.RETREAT_FOR_OBSERVATION, Skill.GRASP,) + observe
                if evidence.get('actual_state_fresh') is True
                and evidence.get('physical_jaw_placement_supported') is True else (Skill.RETREAT_FOR_OBSERVATION,*observe))
    if phase == 'closed':
        return ((Skill.LIFT,) + observe
                if evidence.get('grasp_candidate') is True
                and evidence.get('lift_path_reviewed') is True else observe)
    if phase == 'lifted':
        return Skill.VERIFY, *observe
    if phase == 'verified':
        return (Skill.STOP,) if evidence.get('grasp_confirmed') is True else observe
    return (Skill.STOP,)


def manipulation_choices(state):
    """Opt-in persistent whole-skill graph; legacy visual drills stay unchanged.

The task_runtime module owns phase definitions and durable execution, while this
entry remains the common Agent Skill Graph interface. Offline candidate policy,
not activation of new motor/contact/stop rules.
"""
    from task_runtime.session import PHASE_CHOICES, OBSERVATIONS
    if state['disposition'] != 'active': return ()
    if state['pending_request']: return ('stop',)
    if state['phase'] in ('COMPLETE','STOPPED'): return ()
    return (*PHASE_CHOICES[state['phase']], *OBSERVATIONS, 'stop')
