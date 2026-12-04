"""Visual task entry point using the existing Skill Graph and RobotBridge."""
from dataclasses import asdict
from datetime import datetime, timezone
from math import isfinite
from pathlib import Path
import json
import time
from uuid import uuid4

from .bridge import SkillRequest
from .schemas import Skill
from .skill_graph import visual_choices, validate_visual_request


def require_fresh(snapshot, now, maximum_age=5):
    try:
        image_ns = snapshot.robot_state["camera"][snapshot.camera_id]["received_unix_ns"]
        joint_ns = snapshot.robot_state["joint_state"]["stamp_ns"]
        wall_ns = now.timestamp() * 1e9
        if any(type(ns) is not int or not 0 <= (wall_ns - ns) / 1e9 <= maximum_age
               for ns in (image_ns, joint_ns)) or abs(image_ns - joint_ns) > 250_000_000:
            raise ValueError("stale_or_unpaired_observation")
    except (KeyError, TypeError) as error:
        raise ValueError("observation_timestamps_missing") from error


def parse_decision(answer, choices, target_id, *, coarse_target=False):
    if isinstance(answer, dict) and answer.get("type") == "json_object":
        answer = {key: value for key, value in answer.items() if key != "type"}
    required = {"skill", "target_id", "visible", "center_1000", "reason"}
    if coarse_target:
        required |= {'bbox_1000', 'shape_hint', 'grasp_mode'}
    if (not isinstance(answer, dict) or answer.keys() != required
            or answer["target_id"] != target_id or type(answer["visible"]) is not bool
            or not isinstance(answer["reason"], str)):
        raise ValueError("invalid_visual_schema")
    skill = Skill(answer["skill"])
    if skill not in choices:
        raise ValueError("visual_skill_unavailable")
    center = answer["center_1000"]
    if center is not None and (not answer["visible"] or not isinstance(center, list)
            or len(center) != 2 or any(type(v) not in (int, float)
            or not isfinite(v) or not 0 <= v <= 1000 for v in center)):
        raise ValueError("invalid_visual_center")
    if skill is Skill.VISUAL_ALIGN and center is None:
        raise ValueError("missing_visual_center")
    if skill is Skill.PREPARE_GRASP:
        if coarse_target:
            from .grasp_preparation import target_selection
            if not answer['visible']:
                raise ValueError('target_not_visible')
            target_selection(answer)
        elif center is None:
            raise ValueError('missing_visual_center')
    if skill is Skill.MOVE_TO_OBSERVATION_POSE and not answer["visible"]:
        raise ValueError("target_not_visible")
    return skill, None if center is None else [center[0]*.639, center[1]*.479]


def run_visual_task(instruction, bridge, backend, geometry, output, *, target_id="red_block",
                    simulate=False, max_cycles=5, diagnostic_local=False, reference_image=None,
                    grasp_preview=None, initial_phase="global", grasp_preparer=None,
                    proposal_refresher=None):
    """Record bounded decisions. Submit only through the in-process MockGateway."""
    from .mock_gateway import MockGateway

    if simulate and not isinstance(bridge, MockGateway):
        raise ValueError("Simulation requires MockGateway")
    if grasp_preview is not None and grasp_preparer is not None:
        raise ValueError('choose_legacy_or_coarse_grasp_preparer')
    if proposal_refresher is not None and grasp_preparer is None:
        raise ValueError('proposal_refresh_requires_coarse_target_protocol')
    if not simulate and diagnostic_local:
        raise ValueError("Diagnostic camera switch requires the MockGateway drill")
    if not 1 <= max_cycles <= 20:
        raise ValueError("invalid_cycle_budget")
    out = Path(output)
    out.mkdir(parents=True, exist_ok=False)
    frames = []
    if initial_phase not in ("global", "local"):
        raise ValueError("invalid_initial_phase")
    phase = initial_phase
    previous = None
    last_stamp = {}
    prior_feedback = None
    outcome = "cycle_budget"
    failed_views = {}
    try:
        for cycle in range(max_cycles):
            record = {"phase": phase, "execution": None}
            frames.append(record)
            snap = bridge.observe(timeout=5)
            choices = visual_choices(phase, snap.camera_id,
                prepare_grasp_enabled=grasp_preview is not None or grasp_preparer is not None)
            require_fresh(snap, datetime.now(timezone.utc))
            stamp = snap.robot_state["camera"][snap.camera_id]["received_unix_ns"]
            if stamp <= last_stamp.get(snap.camera_id, 0) or snap.revision == previous:
                raise ValueError("observation_not_refreshed")
            last_stamp[snap.camera_id] = stamp
            previous = snap.revision
            jpeg = snap.images[snap.camera_id]
            image_path = out / f"{cycle}_{snap.camera_id}.jpg"
            image_path.write_bytes(jpeg)
            record.update(camera_id=snap.camera_id, revision=snap.revision, robot_state=snap.robot_state,
                          tcp_fk=snap.tcp_fk, detections=snap.detections, image=image_path.name,
                          choices=[s.value for s in choices])
            context = dict(instruction=instruction, target_id=target_id, camera=snap.camera_id,
                           phase=phase, allowed=record["choices"], robot_state=snap.robot_state,
                           tcp_fk=snap.tcp_fk, target_candidates=snap.detections,
                           prior_feedback=prior_feedback,
                           execution_mode='mock' if simulate else 'read_only',
                           live_cameras_without_physical_motion=bool(simulate and diagnostic_local))
            prompt = ("Return JSON with exactly skill, target_id, visible (boolean), center_1000 "
                      "(two normalized coordinates 0–1000 on a 640×480 D435 image, or null), reason. "
                      "If the target or its top face in the wrist view is occluded or uncertain, "
                      "choose the current observation skill. In global view if visible, choose the "
                      "generic observation pose and center_1000=null. In local view choose visual_align "
                      "with target top-face center or stop if already aligned. Never give motor commands. "
                      "Global 3D candidates may be unverified.\n" + json.dumps(context, ensure_ascii=False, default=str))
            images = [jpeg]
            if snap.camera_id == "d435" and reference_image is not None and grasp_preparer is None:
                images.append(reference_image)
                prompt += ("\nImage 1 is the current D435 frame. Image 2 is the operator-aligned "
                           "reference. If the cube is already aligned with the gripper as in "
                           "image 2, choose stop for review and do not propose another correction.")
            if Skill.PREPARE_GRASP in choices:
                prompt += (" If the red cube top face is visible and suitable for a top-down parallel "
                           "jaw grasp, choose prepare_grasp and return its center. This requests a "
                           "geometry preview for review only. Choose observe_local if uncertain.")
            if grasp_preparer is not None:
                prompt = ("Return JSON with exactly skill, target_id, visible (boolean), center_1000 "
                          "(two 0–1000 coordinates or null), bbox_1000 ([left,top,right,bottom] or null), "
                          "shape_hint (box/cylinder/elongated/unknown), grasp_mode "
                          "(top_down/side/oblique/auto/undetermined), reason. Coordinate endpoints map to "
                          "the actual image's 0..width-1 and 0..height-1. Select the task object, "
                          "not a particular coloured face. prepare_grasp needs a coarse OBJECT box; "
                          "it does NOT need top corners or center_1000. Choose the approach family from the actual views and tool access; auto requests comparison across all implemented box strategies. Side and oblique require confirmed opposing contacts and swept-volume checks, not just a visible top. Geometry will recover the "
                          "surface and independently validate strategy, height, tool frame and paths. "
                          "Never output robot XYZ. Request observations on uncertainty; do not claim "
                          "execution readiness from a box or model confidence. Use prior tool failures "
                          "to change the observation strategy instead of repeating an unchanged view. "
                          "In Mock mode with real cameras, a completed Mock observation-pose request "
                          "does not move the physical arm. Do not assume its camera view changed. "
                          "Global: use move_to_observation_pose only when task target is visible.\n" +
                          json.dumps(context, ensure_ascii=False, default=str))
            record["prompt"] = prompt
            started = time.monotonic()
            try:
                answer, _ = backend.complete(prompt, images=images,
                                            max_tokens=400 if grasp_preparer is not None else 220)
            finally:
                record["model_call"] = backend.last_call
                record["inference_ms"] = round((time.monotonic()-started)*1000, 2)
            skill, center = parse_decision(answer, choices, target_id,
                                          coarse_target=grasp_preparer is not None)
            record.update(decision=answer, center_px=center)
            if skill is Skill.STOP:
                outcome = "model_stop"
                break
            if skill in (Skill.OBSERVE_GLOBAL, Skill.OBSERVE_LOCAL):
                if grasp_preparer is not None and skill is Skill.OBSERVE_GLOBAL:
                    selector = getattr(bridge, 'select_camera', None)
                    if selector is None:
                        outcome = 'camera_switch_unavailable'
                        break
                    selector('d415')
                    phase = 'global'
                record["completion"] = "fresh_frame_required"
                continue
            if proposal_refresher is not None:
                original = snap
                snap = bridge.observe(timeout=5)
                refreshed_image = out / f'{cycle}_refreshed_{snap.camera_id}.jpg'
                refreshed_image.write_bytes(snap.images[snap.camera_id])
                record['refreshed_observation'] = {'revision':snap.revision,
                    'camera_id':snap.camera_id,'image':refreshed_image.name,
                    'robot_state':snap.robot_state,'tcp_fk':snap.tcp_fk}
                try:
                    revised, evidence = proposal_refresher.validate(original,snap,answer)
                    skill,center = parse_decision(revised,choices,target_id,coarse_target=True)
                    record['proposal_refresh'] = dict(evidence,accepted=True)
                    record['refreshed_parameters'] = revised
                    answer = revised
                    last_stamp[snap.camera_id] = snap.robot_state['camera'][snap.camera_id]['received_unix_ns']
                    previous = snap.revision
                except (ValueError,KeyError,TypeError) as error:
                    record['proposal_refresh'] = {'accepted':False,'reason':str(error),
                        'decision_revision':original.revision,'refreshed_revision':snap.revision,
                        'motion_request_generated':False}
                    prior_feedback = {'skill':skill.value,'status':'observe',
                        'reason':str(error),'proposal_refresh_rejected':True}
                    outcome = 'observe_required'
                    continue
            require_fresh(snap, datetime.now(timezone.utc))
            if skill is Skill.PREPARE_GRASP:
                if grasp_preparer is not None:
                    from .grasp_preparation import target_selection
                    proposal = target_selection(answer)
                    record['target_selection'] = proposal
                    preview = grasp_preparer.prepare(snap, proposal)
                else:
                    preview = grasp_preview(snap, center)
                if preview.get("revision") != snap.revision or preview.get("execution_authorized") is not False:
                    raise ValueError("invalid_grasp_preview")
                record["grasp_preview"] = preview
                outcome = "grasp_preview" if preview.get("status") == "preview" else "observe_required"
                if grasp_preparer is not None and preview.get('status') != 'preview':
                    # Different image timestamps at identical arm pose do not
                    # constitute a changed viewpoint. Keep tool feedback explicit.
                    joints = snap.robot_state['joint_state']['position']
                    view = (snap.camera_id, tuple(round(float(q), 2) for q in joints))
                    failed_views[view] = failed_views.get(view, 0)+1
                    prior_feedback = {'skill':'prepare_grasp','status':'observe',
                                      'reason':preview.get('reason'),
                                      'same_view_failures':failed_views[view],
                                      'view_change_required':True}
                    if failed_views[view] < 2:
                        continue
                    outcome = 'view_change_required'
                break
            if not simulate:
                outcome = "read_only_proposal"
                break
            if skill is Skill.VISUAL_ALIGN:
                if diagnostic_local or geometry is None:
                    outcome = "local_geometry_not_admitted"
                    break
                delta = geometry.delta(center, snap, datetime.now(timezone.utc), simulation=True)
                params = {"delta_base_m": delta, "frame_id": geometry.frame_id}
            else:
                params = {"pose_id": "e08_right_observation"}
            request = SkillRequest(uuid4().hex, skill, target_id, params,
                                   {"simulation_only": True}, snap.revision)
            validate_visual_request(request, snap, phase, target_id)
            record["request"] = asdict(request)
            try:
                result = bridge.submit(request, timeout=5)
            except TimeoutError:
                result = bridge.status(request.request_id, timeout=5)
            record["execution"] = asdict(result)
            prior_feedback = record["execution"]
            if result.status != "completed" or not result.success:
                outcome = result.error or "execution_unconfirmed"
                break
            record["completion"] = "fresh_frame_required"
            if skill is Skill.MOVE_TO_OBSERVATION_POSE:
                phase = "local"
    except (OSError, ValueError, KeyError, TypeError) as error:
        frames[-1]["error"] = str(error)
        outcome = "observe_required"
    report = dict(outcome=outcome, cycles=frames, simulated=simulate, hardware_motion_calls=0)
    (out/"trace.json").write_text(json.dumps(report, ensure_ascii=False, indent=2, default=str)+"\n")
    return report
