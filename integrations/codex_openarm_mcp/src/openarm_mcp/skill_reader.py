"""Pure projection of the optional grasp evidence; no executor imports.

A proposal context describes evidence, never hardware authorization. Live stages
come from guarded-executor receipts; model assertions cannot complete a motion.
"""
from pathlib import Path
import sys
from copy import deepcopy
import math

from .errors import AdapterError

SKILL_TOOLS = ("get_available_skills", "validate_skill_proposal")


def preload_contracts():
    root = Path(__file__).resolve().parents[4] / "external/openarm_agent"
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))
    from openarm_agent.action_evidence import proposals, grasp_admission
    if Path(sys.modules[proposals.__module__].__file__).resolve() != root / "openarm_agent/action_evidence.py":
        raise AdapterError("evidence_source_mismatch", "Unexpected action contract source.")
    from openarm_agent.schemas import Skill
    return proposals, grasp_admission, tuple(s.value for s in Skill)


def tool_schema(name):
    props = {"snapshot_id": {"type": "string"}}
    required = ["snapshot_id"]
    if name == 'get_available_skills':
        props['proposal']={'type':'object','additionalProperties':False,
            'required':['skill','parameters'],'properties':{'skill':{'type':'string'},'parameters':{'type':'object'}},
            'description':'Optional Agent-selected proposal. Query and run the ORIGINAL proposal validator in one call, with the same snapshot TTL and inferred source/revisions/state version; no execution.'}
        props['task_goal'] = {'type': 'string', 'minLength': 1, 'maxLength': 2048}
        props['target_assessment'] = {'type': 'object', 'additionalProperties': False,
            'required': ['camera_name', 'revision', 'target_visible', 'reason'],
            'properties': {'camera_name': {'type': 'string', 'enum': ['d415', 'd435']},
                'revision': {'type': 'string'}, 'target_visible': {'type': 'boolean'},
                'reason': {'type': 'string', 'minLength': 1, 'maxLength': 2048}}}
    if name == "validate_skill_proposal":
        props.update(skill={"type": "string"}, parameters={"type": "object"},
                     revisions={"type": "object"}, source={"type": "string", "enum": ["robot_bridge", "replay"]})
        props["state_version"] = {"type": "string"}
        required += ["skill", "parameters", "revisions", "source", "state_version"]
    return {"type": "object", "properties": props, "required": required, "additionalProperties": False}


class SkillReader:
    def __init__(self, store, stage_evidence=None):
        self.store = store
        self.choices, self.admission, self.registered = preload_contracts()
        self.live_contexts = {}
        self.prepared_contexts = {}
        if stage_evidence is None:
            from .stage_evidence import StageEvidence
            stage_evidence=StageEvidence()
        self.stage_evidence=stage_evidence

    def call(self, name, args):
        schema = tool_schema(name)
        if (name not in SKILL_TOOLS or type(args) is not dict
                or set(args) - set(schema["properties"])
                or set(schema["required"]) - set(args)):
            raise AdapterError("invalid_arguments", "Invalid skill query arguments.")
        snap = self.store.get(args["snapshot_id"])
        frames = snap["frames"]
        revisions = {c: f.get("revision") for c, f in frames.items()}
        sources = {f.get("source") for f in frames.values()}
        source = next(iter(sources)) if len(sources) == 1 else "mixed"
        contexts = [f.get("task_context") for f in frames.values()]
        context = contexts[0] if contexts and all(c == contexts[0] for c in contexts) else None
        stage=self.stage_evidence.current(snap) if source=='robot_bridge' else None
        if name == 'get_available_skills' and ('target_assessment' in args or 'task_goal' in args):
            assessment = args.get('target_assessment')
            goal = args.get('task_goal')
            if (source != 'robot_bridge'
                    or type(goal) is not str or not 0 < len(goal.strip()) <= 2048
                    or type(assessment) is not dict
                    or set(assessment) != {'camera_name', 'revision', 'target_visible', 'reason'}):
                raise AdapterError('invalid_task_assessment', 'Expected a captured-snapshot-bound visual assessment and task goal; this is not execution clearance.')
            camera = assessment['camera_name']
            if (type(camera) is not str or camera not in frames or assessment['revision'] != revisions.get(camera)
                    or type(assessment['target_visible']) is not bool
                    or type(assessment['reason']) is not str or not 0 < len(assessment['reason'].strip()) <= 2048):
                raise AdapterError('task_observation_mismatch', 'Visual assessment does not match the captured observation.')
            # Visibility is a model assertion, not completion of a physical skill.
            # In particular a wrist image does not prove arrival at observation pose.
            phase=stage['phase']
            previous=self.live_contexts.get(snap['snapshot_id'])
            assessments={}
            if previous is not None:
                if (previous.get('phase')!=phase or previous.get('stage_token')!=stage['stage_token']
                    or previous.get('task_goal')!=goal):
                    raise AdapterError('task_context_conflict','Task or executor stage changed; capture a new snapshot.')
                assessments=deepcopy(previous.get('visual_assessments',{}))
                old=previous.get('visual_assessment',{})
                if old.get('camera_name'):assessments.setdefault(old['camera_name'],old)
                old=assessments.get(camera)
                if old and (old.get('revision')!=assessment['revision'] or old.get('target_visible')!=assessment['target_visible']):
                    raise AdapterError('task_context_conflict','Contradictory assessment for the same camera; capture a new snapshot.')
            assessments[camera]=deepcopy(assessment)
            facts=deepcopy(stage['evidence'])
            expected='d415' if phase=='global' else 'd435'
            if expected in assessments:
                facts['global_target_visible' if phase=='global' else 'local_target_visible']=assessments[expected]['target_visible']
            candidate={'phase':phase,'task_goal':goal,'visual_assessment':deepcopy(assessments.get(expected,assessment)),
                'visual_assessments':assessments,'stage_token':stage['stage_token'],
                'source':'codex_visual_assessment_not_independently_verified','evidence':facts}
            if len(self.live_contexts) >= 8 and snap['snapshot_id'] not in self.live_contexts:
                self.live_contexts.pop(next(iter(self.live_contexts)))
            self.live_contexts[snap['snapshot_id']] = candidate
        if source == 'robot_bridge':
            context = self.live_contexts.get(snap['snapshot_id'])
            if context and (context['phase']!=stage['phase'] or context.get('stage_token')!=stage['stage_token']):
                context=None
        if source == "replay" and not context:
            raise AdapterError("task_observation_mismatch", "Historical observation lacks a matching task context.")
        phase = context['phase'] if context else stage['phase'] if stage else 'global'
        facts = context["evidence"] if context else deepcopy(stage['evidence']) if stage else {}
        prepared=self.prepared_contexts.get(snap['snapshot_id'])
        if prepared and (not stage or prepared['stage_token']!=stage['stage_token'] or prepared.get('source_phase',prepared['phase'])!=phase):
            prepared=None
        physical_phase=phase
        if prepared:
            phase=prepared['phase']
            facts={**facts,**deepcopy(prepared['evidence'])}
        from .recovery import observation_reference
        if source == 'robot_bridge':
            facts = {**facts, 'observation_reference_available': bool(
                observation_reference(stage) and frames.get('d415', {}).get('valid')
                and revisions.get('d415'))}
        allowed = [s.value for s in self.choices(facts)]
        state_version = snap["snapshot_id"] + ":" + phase
        if prepared and stage and prepared['stage_token']==stage['stage_token']:
            state_version+=':prepared:'+prepared['bundle_id']
        if source == 'robot_bridge' and context:
            state_version += ':visual_assessment_bound'
        if stage and stage['stage_token']:
            state_version += ':'+stage['stage_token']
        invalid = not frames or any(not f.get("valid") or not f.get("revision") for f in frames.values()) or bool(stage and stage.get('snapshot_incompatible'))
        body = {"valid": True, "source": source, "snapshot_id": snap["snapshot_id"],
                "state_version": state_version, "revisions": revisions, "phase": phase, "physical_phase":physical_phase,
                "task_context": deepcopy(context),
                "phase_origin": "sealed_replay_context" if source == "replay" else stage['stage_origin'],
                "stage_evidence":deepcopy(stage),
                "capability_scope":"grasp_action_evidence_only_not_global_robot_state_machine",
                "phase_scope":"internal_grasp_progress_not_generic_action_admission",
                "workflow":"Optional evidence query. Choose actions independently.",
                "evidence_provider": "openarm_agent.action_evidence.proposals",
                "continuation_preparation": {"tool":"prepare_skill_execution",
                    "skills":["visual_align","grasp","lift"],
                    "meaning":"Registered continuation skills require program-produced current-state evidence before execution. No model assertion advances a phase."},
                "recovery_options": recovery_options(stage,physical_phase),
                "execution_authorized": False, "executed": False,
                "cache_age_seconds": snap["cache_age_seconds"], "cache_expired": snap["cache_expired"],
                "analysis_usable":True,"requires_execution_revalidation":True,
                "age_exceeds_advisory_window":snap.get('age_exceeds_advisory_window',False),
                "evidence_scope":"captured_observation_task_proposal_not_execution_clearance",
                "limitations": ["Visual target assessment is snapshot-bound but not independently verified; it never proves a physical phase transition.",
                               "No geometry, motion planning, collision or hardware admission has been performed."]}
        if name == "get_available_skills":
            body["skills"] = [{"name": s, "registered": True, "registration_scope": "Skill enum; not proof of real executor availability",
                "available": s in allowed and not invalid and parameter_schema(s) is not None and not input_blockers(s, frames),
                "evidence_supported": s in allowed,
                "parameter_schema": parameter_schema(s),
                "preconditions": ["action-specific evidence", "matching captured snapshot provenance and revision"],
                "unavailable_reasons": (["snapshot_invalid_or_expired"] if invalid else [])
                    + (["action_evidence_missing"] if s not in allowed else [])
                    + (["parameter_contract_not_exposed_in_stage34"] if parameter_schema(s) is None else [])
                    + input_blockers(s, frames)}
                for s in self.registered]
            body["state_updates"] = "Read-only projection of executor receipts; images and model claims never complete a physical stage."
            if 'proposal' in args:
                proposal=args['proposal']
                if (type(proposal) is not dict or set(proposal)!={'skill','parameters'}
                    or type(proposal['skill']) is not str or type(proposal['parameters']) is not dict):
                    raise AdapterError('invalid_arguments','Expected a skill and parameter object for atomic proposal validation.')
                body['proposal_validation']=self.call('validate_skill_proposal',{
                    'snapshot_id':args['snapshot_id'],'skill':proposal['skill'],'parameters':proposal['parameters'],
                    'state_version':state_version,'source':source,'revisions':revisions})
            return body
        reasons = []
        if source=='robot_bridge' and args['skill'] in ('approach','visual_align','grasp','lift','retreat_for_observation'):
            if (not prepared or prepared['skill']!=args['skill']
                or type(args['parameters']) is not dict or args['parameters'].get('bundle_id')!=prepared['bundle_id']):
                reasons.append('matching_program_preparation_required')
        if type(args["skill"]) is not str or args["skill"] not in allowed:
            reasons.append("proposal_evidence_missing")
        if args["skill"] not in self.registered:
            reasons.append("unregistered_skill")
        if not valid_parameters(args["skill"], args["parameters"]):
            reasons.append("invalid_or_unavailable_parameter_contract")
        if args["state_version"] != state_version:
            reasons.append("task_state_version_mismatch")
        if args["revisions"] != revisions:
            reasons.append("observation_revision_mismatch")
        if args["source"] != source or source not in ("robot_bridge", "replay"):
            reasons.append("observation_source_mismatch")
        reasons.extend(input_blockers(args["skill"], frames, args["parameters"].get("camera_id") if type(args["parameters"]) is dict else None))
        if args["skill"] == "grasp":
            ok, reason = self.admission(revision=revisions.get("d435"), readiness=facts.get("readiness", {}),
                                        closure_state=facts.get("closure_state", "unknown"))
            if not ok:
                reasons.append(reason)
        if stage and stage.get('snapshot_incompatible'):
            reasons.append('observation_predates_confirmed_execution')
        if not frames or any(not f.get("valid") or not f.get("revision") for f in frames.values()):
            reasons.append("observation_invalid_or_missing")
        body.update(accepted=not reasons, rejection_reasons=reasons,
                    skill=args["skill"], parameters=args["parameters"],
                    validation_scope="readonly_proposal_only_not_execution_clearance")
        return body


EMPTY = {"type": "object", "properties": {}, "additionalProperties": False}


def parameter_schema(skill):
    if skill in ("observe_global", "observe_local", "stop", "verify"):
        return deepcopy(EMPTY)
    if skill=='move_to_observation_pose':
        return {'type':'object','properties':{'pose_id':{'type':'string','enum':['e08_right_observation']}},
                'required':['pose_id'],'additionalProperties':False}
    if skill in ('approach','visual_align','grasp','lift','retreat_for_observation'):
        return {'type':'object','required':['bundle_id'],'additionalProperties':False,
                'properties':{'bundle_id':{'type':'string','pattern':'^[a-zA-Z0-9_-]{1,80}$'}}}
    if skill == "prepare_grasp":
        return {"type": "object", "required": ["camera_id", "bbox_1000", "semantic_target_id", "grasp_strategy"],
            "properties": {"camera_id": {"type": "string", "enum": ["d415", "d435"]},
              "bbox_1000": {"type": "array", "description": "[x_min,y_min,x_max,y_max] normalized to image width/height 0..1000, enclosing full visible target", "minItems": 4, "maxItems": 4,
                            "items": {"type": "number", "minimum": 0, "maximum": 1000}},
              "semantic_target_id": {"type": "string", "minLength": 1, "maxLength": 128},
              "grasp_strategy": {"type": "string", "enum": ["top_down", "side", "oblique", "auto", "handle", "undetermined"]}},
            "additionalProperties": False}
    return None


def valid_parameters(skill, params):
    schema = parameter_schema(skill)
    if schema is None or type(params) is not dict:
        return False
    if skill=='move_to_observation_pose':
        return params=={'pose_id':'e08_right_observation'}
    if skill in ('approach','visual_align','grasp','lift','retreat_for_observation'):
        import re
        return set(params)=={'bundle_id'} and type(params['bundle_id']) is str and re.fullmatch(r'[a-zA-Z0-9_-]{1,80}',params['bundle_id']) is not None
    if skill != "prepare_grasp":
        return not params
    if set(params) != set(schema["properties"]):
        return False
    box = params["bbox_1000"]
    return (params["camera_id"] in ("d415", "d435") and type(box) is list and len(box) == 4
        and all(type(x) in (int, float) and math.isfinite(x) and 0 <= x <= 1000 for x in box)
        and box[0] < box[2] and box[1] < box[3]
        and type(params["semantic_target_id"]) is str and 0 < len(params["semantic_target_id"].strip()) <= 128
        and type(params["grasp_strategy"]) is str
        and params["grasp_strategy"] in schema["properties"]["grasp_strategy"]["enum"])


def input_blockers(skill, frames, camera=None):
    if skill != "prepare_grasp":
        return []
    if camera is None:
        choices = [input_blockers(skill, frames, c) for c in ("d415", "d435")]
        return [] if any(not v for v in choices) else list(dict.fromkeys(e for v in choices for e in v))
    frame = frames.get(camera, {})
    parts = frame.get("components", {})
    result = []
    if not frame.get("depth_bytes") or not parts.get("intrinsics"):
        result.append("rgbd_geometry_inputs_missing")
    if not parts.get("joint_state"):
        result.append("robot_state_missing")
    return result


def recovery_options(stage,phase):
    retreat={"physical_phase":phase,"preparation_tool":"prepare_skill_execution","skill":"retreat_for_observation",
        "retreat_modes":["support_normal","reverse_approach"],
        "requires":"fresh dual RGB-D, measured open gripper, matching executor receipt, observed occupancy and original path/collision checks",
        "meaning":"Old target may be contradicted. Program derives clearance from actual FK and prior pregrasp, never closes or replays a path. After verified retreat use NEW dual observation and NEW grasp geometry."}
    if phase=='aligned':return retreat
    if phase=='approached':
        return {"physical_phase":phase,"preparation_tool":"prepare_skill_execution","skill":"approach",
            "requires":"current dual-camera snapshot, fresh wrist target assessment, new preview/candidate and original complete preparation",
            "meaning":"Replacement preparation preserves completed receipt; no stage reset.","alternative":retreat}
    if phase=='interrupted' and stage.get('reference_reconciled'):
        return {'physical_phase':phase,'preparation_tool':'prepare_skill_execution','skill':'visual_align',
            'parent_bundle_id':stage['receipt']['bundle_id'],
            'requires':'operator-approved measured-reference reconciliation, new dual RGB-D assessment and original actual-bound checks'}
    return None
