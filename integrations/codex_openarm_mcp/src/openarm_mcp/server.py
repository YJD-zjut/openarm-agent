"""Official SDK stdio server; self-inspection plus opt-in fixed-GET observations."""
import argparse
import hashlib
from contextlib import redirect_stdout
from functools import partial
import json
import logging
from pathlib import Path
import sys
import time

import anyio
from mcp import types
from mcp.server.lowlevel import Server
from mcp.server.stdio import stdio_server

from . import __version__
from .config import AdapterConfig, load_config
from .contracts import TOOL_NAMES, OBSERVATION_TOOL_NAMES, install_readonly_boundary
from .errors import AdapterError, BoundaryViolation, ConfigError
from .tools import robot, skills

LOGGER = logging.getLogger("openarm_mcp")
# Captured once when the server module is loaded, for fixed-version trials.
LOADED_SOURCE_SHA256 = {
    name: hashlib.sha256(Path(__file__).with_name(name).read_bytes()).hexdigest()
    for name in ('server.py', 'continuation_review.py', 'continuous_attempt.py', 'skill_preparation.py')
}


class _StderrParser(argparse.ArgumentParser):
    def _print_message(self, message, file=None):
        super()._print_message(message, file=sys.stderr)

    def error(self, message):
        # argparse's default error includes unrecognized argument values.
        super().error("Invalid command-line arguments.")


class _SafeToolParams(types.CallToolRequestParams):
    # SDK validation happens before dispatch. Do not echo malformed input values.
    model_config = {"hide_input_in_errors": True}


def configure_logging(config: AdapterConfig):
    logging.basicConfig(level=config.log_level, stream=sys.stderr,
                        format="%(levelname)s openarm_mcp: %(message)s", force=True)
    # SDK debug logging can contain protocol inputs. Never log those values.
    logging.getLogger("mcp").setLevel(logging.CRITICAL)
    logging.getLogger("mcp_types").setLevel(logging.CRITICAL)


def _result(body, *, error=False, extra=()):
    return types.CallToolResult(
        # One structured payload; avoid serializing the entire body a second
        # time when native tool wrappers forward both content and structuredContent.
        content=[types.TextContent(type="text", text=json.dumps({
            'status':body.get('status'),'valid':body.get('valid'),
            'error':body.get('error'),'data_location':'structuredContent'},allow_nan=False)), *extra],
        structured_content=body, is_error=error,
    )


def dispatch_tool(name, arguments):
    """No arbitrary registry, import path, callable, URL or execution parameter."""
    try:
        if type(name) is not str or name not in TOOL_NAMES:
            raise BoundaryViolation()
        if arguments is not None and (type(arguments) is not dict or arguments):
            raise AdapterError("invalid_arguments", "This tool accepts no arguments.")
        if name == "get_adapter_status":
            return _result(robot.get_adapter_status())
        if name == "get_adapter_capabilities":
            return _result(skills.get_adapter_capabilities())
        raise BoundaryViolation()
    except AdapterError as error:
        LOGGER.warning("Tool request rejected (%s).", error.code)
        return _result({"error": {"code": error.code, "message": error.message}}, error=True)
    except Exception:
        # Do not echo exception text, arguments or tracebacks into logs or MCP.
        LOGGER.error("Tool request failed (internal_error).")
        return _result({"error": {"code": "internal_error", "message": "Adapter tool failed."}}, error=True)


def create_server(observations=None, skill_reader=None, replay_reader=None, grasp_preview=None, skill_execution=None):
    from .run_context import RunContext,ToolTiming
    run_context=RunContext(observations.store) if observations is not None else None
    timing=ToolTiming()
    from contextvars import ContextVar
    from .attempt_jobs import AttemptJobs
    jobs=AttemptJobs(Path(__file__).resolve().parents[2]/'runtime/attempts')
    internal_attempt=ContextVar('internal_attempt',default=False)
    preparation=None
    if skill_execution is not None and observations is not None:
        from .skill_preparation import SkillPreparation
        preparation=SkillPreparation(observations.store,skill_reader,armed=skill_execution.armed,grasp_preview=grasp_preview)
    async def list_tools(context, params):
        tools = [
            types.Tool(
                name=name,
                description=("Read the adapter's own status; no robot data."
                             if name == "get_adapter_status"
                             else "Read the adapter's fixed capabilities and denied operations."),
                input_schema={"type": "object", "properties": {}, "additionalProperties": False},
                annotations=types.ToolAnnotations(read_only_hint=True, destructive_hint=False,
                                                  idempotent_hint=True, open_world_hint=False),
            ) for name in TOOL_NAMES]
        if observations is not None:
            from .observation_tools import tool_schema
            tools.extend(types.Tool(name=name, description=(
                "Read one captured RobotBridge observation. Optional snapshot_id reuses cached evidence; "
                "timestamps and per-camera revisions are retained. Never executes robot actions. "
                "get_robot_snapshot with both cameras returns decision_evidence: numeric depth analysis from EACH camera, "
                "including decision_summary with separate full-frame and target-region depth statistics for each camera, "
                "depth visualizations, paired FK/gripper and nominal jaw envelopes; when available it also includes earlier "
                "same-task dual RGB, depth-supported target geometry and completed execution feedback. Read decision_image_order "
                "and compare earlier/current evidence. A failed fresh fit does not automatically invalidate prior geometry; "
                "its continued applicability is unknown and must be assessed, never assumed. This is not point-cloud fusion "
                "or permission to override original collision checks. "
                "Image-returning tools provide ImageContent. When called via functions.exec, forward each image block "
                "with image(block), and print structuredContent ONCE; do not also print its duplicate text content. text(result) alone does "
                "not display the images to the model and serializes binary Base64 as text."),
                input_schema=tool_schema(name),
                annotations=types.ToolAnnotations(read_only_hint=True, destructive_hint=False,
                                                  idempotent_hint=False, open_world_hint=False))
                         for name in OBSERVATION_TOOL_NAMES)
        if skill_reader is not None:
            from .skill_reader import SKILL_TOOLS, tool_schema as skill_schema
            tools.extend(types.Tool(name=name, description="Query or validate an evidence-bound skill proposal, never execute it. get_available_skills optionally accepts proposal={skill,parameters} and returns proposal_validation from the SAME original validator in one call, avoiding an extra model roundtrip without refreshing captured timestamps. Captured evidence remains analyzable after the advisory age window; execution always requires current feedback and original guards. Workflow: D415 global target assessment -> move_to_observation_pose(pose_id=e08_right_observation) -> confirmed execution and NEW D435 target assessment -> prepare_grasp. observe_global/observe_local READ cameras; they never reposition the arm. Phase advances only from current-driver executor receipt, never model claims or image visibility alone. Registered, graph-admitted, proposal-available and execution-ready are different.",
                input_schema=skill_schema(name), annotations=types.ToolAnnotations(read_only_hint=True, destructive_hint=False))
                for name in SKILL_TOOLS)
        if replay_reader is not None:
            from .replay_reader import tool_schema as replay_schema
            tools.append(types.Tool(name="get_replay_observation", description="Read fixed sealed historical RGB-D evidence and task context, explicitly replay; never current robot state. When using functions.exec, forward each ImageContent using image(block); text only structuredContent metadata, not the entire result.",
                input_schema=replay_schema(), annotations=types.ToolAnnotations(read_only_hint=True, destructive_hint=False)))
        if grasp_preview is not None:
            from .grasp_preview import TOOLS, schema
            tools.extend(types.Tool(name=name, description="Read-only existing grasp geometry or private-domain MoveIt feasibility. No execution permission. Uses snapshot/preview references, never model-guessed TCP coordinates. prepare_grasp_preview requires object_id='red_cube', snapshot_id, camera_name, strategy and bbox_1000; check_grasp_plan requires preview_id and candidate_id. Geometry supports D415, D435, or camera_name=auto with camera_regions for each assessed camera. In auto mode provide per-camera target ROIs, optional per-camera support patches and optional preferred_camera; bbox_1000 remains required for backward compatibility but each camera uses its own region. Both cameras are independently evaluated with existing geometry functions; unusable geometry does not invalidate the other camera. Original camera_evidence selects usable primary geometry and reports base-frame disagreement without averaging, forced point-cloud fusion, synchronization claims or new thresholds. Use both cameras for visual decisions; ROI/face localization uses the existing program recovery, not guessed precise corners. A perception/depth rejection happens before strategy generation, so changing strategy alone cannot repair missing depth. isolated_moveit_unavailable means the optional private diagnostic host is unavailable, NOT that IK or collision checks rejected a candidate. Semantic candidates may still be handed to the separately connected original program-side production preparation; they remain unvalidated until that original checker passes. Never execute an unvalidated candidate or confuse the diagnostic host with the production MoveIt service. check_grasp_plan may optionally choose an available planning_scenario shown by the preview; logged opening is not same-frame/live measurement. Replay previews are immutable artifacts, never fresh robot state. Full-chain results are in planning.segments, including a hypothetical carried-object check with no new collision exemptions.",
                input_schema=schema(name), annotations=types.ToolAnnotations(read_only_hint=True,destructive_hint=False)) for name in TOOLS)
        if skill_execution is not None:
            from .skill_execution import schema as execution_schema
            from .skill_execution import continuous_schema
            tools.append(types.Tool(name='execute_skill',
                description='Invoke the existing guarded pose executor for a program-prepared current-state bundle: move_to_observation_pose, approach, visual_align (final approach), grasp (closure), lift, or retreat_for_observation (open-gripper recovery). Continuations require a NEW program bundle from prepare_skill_execution and the matching current executor receipt. Contact_candidate is not grasp confirmation; lift never reuses the old table waiver. Observation motion does not open/close the gripper; successful verified arrival records the local observation stage, and a NEW wrist image must establish target visibility before prepare_grasp. Approach requires that original local preparation stage; diagnostic geometry previews alone do not admit execution. An approach bundle may include original opening preparation, measured feedback and path revalidation. Never supply coordinates, paths, opening values or shell commands. Default validates only; live operation requires the separately confirmed session launch. No automatic retry. Motion completion is not grasp success. passive guard CAN_sends=0 is NOT an actuator count; inspect motion_evidence for interrupted publications. Only reconciled interrupted visual_align can be freshly prepared for continuation; never replay a consumed failed bundle.',
                input_schema=execution_schema(),annotations=types.ToolAnnotations(
                    read_only_hint=not skill_execution.armed,destructive_hint=skill_execution.armed,
                    idempotent_hint=not skill_execution.armed,open_world_hint=False)))
        if preparation is not None:
            from .skill_preparation import schema as preparation_schema
            attempt_schema=preparation_schema()
            attempt_schema['properties']['attempt_id']={'type':'string','pattern':'^[0-9a-f]{32}$'}
            attempt_schema['required'].append('attempt_id')
            tools.append(types.Tool(name='get_grasp_attempt_status',description='Wait up to 60 seconds by default for final result, decision or stop; optional wait_seconds=0..120. Query never dispatches or cancels motion. After interruption query the same identity; unknown ownership forbids replay.',input_schema={'type':'object','properties':{'attempt_id':{'type':'string','pattern':'^[0-9a-f]{32}$'},'wait_seconds':{'type':'number','minimum':0,'maximum':120,'default':60}},'required':['attempt_id'],'additionalProperties':False}))
            attempt_schema['properties']['skill']['enum']=['approach','visual_align','grasp','lift']
            tools.append(types.Tool(name='execute_grasp_attempt',
                description='V2 NORMAL GRASP ENTRY. For ordinary cube pick explicitly use search_scope=task and permit major/minor faces unless the task forbids a face; candidate IDs are optional preferences within coverage. Use selected for deliberate exact-ID operations. Supports ONLY approach, visual_align, grasp, lift. Observation pose uses prepare_skill_execution and execute_skill first, followed by a new local assessment and preview. After that prefer this tool over individual prepare/execute. Resume at the next actual incomplete stage after needs_agent_decision. Start a persisted continuous attempt using a unique 32-character hexadecimal attempt_id; poll get_grasp_attempt_status. Prepare and execute admitted stages using the original producer and guarded executor. Uses the same fresh snapshot assessment as prepare_skill_execution; never submit prebuilt future bundles. Returns new dual-camera evidence and needs_agent_decision when the next transition requires visual judgement. Does not infer readiness, retry or replay.',
                input_schema=attempt_schema, annotations=types.ToolAnnotations(
                    read_only_hint=not skill_execution.armed, destructive_hint=skill_execution.armed,
                    idempotent_hint=False, open_world_hint=False)))
            tools.append(types.Tool(name='prepare_skill_execution',
                description='retreat_for_observation recovers from approached/aligned with an open gripper after target displacement or occlusion. Supply retreat_mode support_normal or reverse_approach; no coordinates or distance. It accepts target_still_applicable=false/null because the OLD target is invalid; this never authorizes closure. Current feedback and fresh RGB-D occupancy plus original planner/collision checks are mandatory. Successful executed retreat records a local observation stage, then use NEW images and NEW preview for grasp. A new skill selection is required; no automatic movement from review. Within this same Codex task, prepare move_to_observation_pose, approach, visual_align, grasp or lift; continue after each confirmed receipt without waiting for another user instruction within the authorized task. Observation and approach preparation reuse original program planners; approach requires preview_id plus a generated candidate_id or an ordered candidate_ids list from the SAME snapshot; the program applies original full checks in that chosen order and stops at the first valid bundle, avoiding a GPT roundtrip for each deterministic failure. All candidates still need independent original checks. Use the SAME snapshot and current wrist target assessment. User-approved recovery permits replacement preparation from confirmed approached state while preserving physical_phase and binding the current receipt; it never resets to global/local or automatically returns to observation pose. A new candidate/path must pass original complete preparation. parent_bundle_id can be omitted to resolve the actual current receipt. target_still_applicable=null performs a no-motion evidence review and is not task termination or execution permission. Never set it true merely to pass a gate. Prepare visual_align (final approach), grasp (closure) or lift from the current parent execution receipt and a NEW live dual-camera snapshot. Program derives poses from the admitted parent candidate; never supply coordinates. assessment.revisions must match the snapshot. Original guards and graph are reused. Grasp needs evidence-supported jaw placement, NOT both fingers visible in RGB. The open right finger is normally hidden by viewpoint. Use snapshot closure_geometry_review: measured slide, paired FK, two predicted envelopes and dual RGB-D target relations. Do not retreat or reject solely for hidden-right-finger visibility; retain prediction/observation distinction and all original checks; contact candidate is not grasp success. Lift needs a carried-object scene. User-approved candidate-carry attachment requires an actual closed/contact_candidate receipt plus current candidate_carry_supported evidence; it remains a planning hypothesis and never sets grasp_confirmed. Preserve the existing approved, narrowly scoped initial cube/table support-departure handling; all other original collisions remain blocking. Do not extend its scope. This reads hardware feedback and checks paths but sends NO motion. Only in an armed session, lift preparation can reuse existing SceneManager under the existing approved grasp-confirmed or candidate-carry semantics (cube and two opposing fingers only), without additional touch links or exemptions; the transaction is read back and retained even if later path checks reject. A returned bundle still requires separately armed execute_skill. Rejection is not execution.',
                input_schema=preparation_schema(),annotations=types.ToolAnnotations(read_only_hint=not skill_execution.armed,destructive_hint=skill_execution.armed)))
        for tool in tools:
            schema=tool.input_schema
            if tool.name in ('get_available_skills','validate_skill_proposal','prepare_grasp_preview','prepare_skill_execution','execute_grasp_attempt'):
                schema['required']=[k for k in schema.get('required',[]) if k!='snapshot_id']
            if tool.name=='get_available_skills':
                schema['properties']['target_assessment']['required']=[k for k in schema['properties']['target_assessment']['required'] if k!='revision']
            if tool.name in ('prepare_skill_execution','execute_grasp_attempt'):
                schema['properties']['assessment']['required']=[k for k in schema['properties']['assessment']['required'] if k!='revisions']
                schema['allOf']=[{'if':{'properties':{'skill':{'const':'grasp'}}},'then':{'properties':{'assessment':{'required':['grasp_ready','two_jaw_geometry_verified','concrete_blockers']}}}}]
            if tool.name=='validate_skill_proposal':schema['required']=['skill','parameters']
            if tool.name=='execute_skill':schema['required']=['skill']
            if tool.name=='prepare_grasp_preview':
                tool.description='Read-only RGB-D grasp geometry. Choose object_id=red_cube and strategy; never guess TCP coordinates. Single-camera requires bbox_1000. For dual camera use camera_name=auto and camera_regions={"d415":{"bbox_1000":[xmin,ymin,xmax,ymax]},"d435":{"bbox_1000":[xmin,ymin,xmax,ymax]}} with independently assessed ROIs. No top-level bbox is needed in auto mode; support_region_1000/support_reason must also be inside each camera region. Both geometries remain referenced for local production search; disagreement is reported without forced fusion. Historical calibration is unverified, never execution clearance. Same-input previews are reused. Candidate generation, geometry validity, motion planning and execution readiness are separate results.'
            if tool.name=='check_grasp_plan':
                tool.description='Optional private-domain three-stage planning diagnostic from preview_id and candidate_id. Not required before production prepare_skill_execution/execute_grasp_attempt. isolated_moveit_unavailable means the diagnostic host is missing, not that production planning failed. Never executes or authorizes motion.'
            if tool.name in ('get_available_skills','prepare_grasp_preview','prepare_skill_execution','execute_skill'):
                tool.description+=' A+ references: omit snapshot_id to use the latest captured snapshot without refreshing it; omit assessment revisions to bind that snapshot exactly. execute_skill may omit bundle_id only for the last prepared same-skill bundle in this MCP process. Never default a physical readiness/confirmation flag. Reuse valid post_motion_observation. Prefer ordered candidate_ids for alternatives. Private check_grasp_plan is diagnostic, not required before production preparation.'
            if tool.name in ('prepare_skill_execution','execute_grasp_attempt'):
                tool.description+=' EXACT INPUT CONTRACT: {"skill":"move_to_observation_pose","assessment":{"target_still_applicable":true,"reason":"your current evidence"}}. true is ONLY your evidence-based judgement; null requests review. For ordinary unconstrained cube pick ALWAYS explicitly set search_scope=task and allow both major/minor faces; selected is reserved for deliberate exact-ID operations. For normal approach use search_scope=task with task_constraints={"face_pairs":["major","minor"]} (field name is face_pairs, NOT permitted_face_pairs), optional strategies/pose_estimates and optional candidate_ids as preferences. search_scope=selected confines search to explicit IDs. Task scope covers both allowed faces through two discrete levels under search_budget_seconds (default90); budget exhaustion is recoverable. Supplemental pose generation is offline-only until full validation. For grasp additionally place grasp_ready, two_jaw_geometry_verified, concrete_blockers INSIDE assessment. Allowed assessment fields: revisions,target_still_applicable,reason,grasp_ready,two_jaw_geometry_verified,concrete_blockers,grasp_confirmed,candidate_carry_supported. Do NOT pass task_goal, pose_id, parameters, target_assessment, visual_assessment, camera_name, target_visible or grasp_candidate to this tool. Those belong to different tools or are unregistered. A schema error requires correcting these fields, not new images.'
            if tool.name=='execute_grasp_attempt':
                tool.description=tool.description.replace('EXACT INPUT CONTRACT: {\"skill\":\"move_to_observation_pose\"', 'EXACT INPUT CONTRACT: {\"skill\":\"approach\"')
                tool.description+=' Representative preparation covers remaining directions of your selected strategies and can try another valid same-snapshot camera geometry locally; no new observation, strategy or motion permission is inferred. Exhaustive preserves exactly your submitted IDs.'
        return types.ListToolsResult(tools=tools)

    async def call_tool_impl(context, params):
        if params.name=='get_grasp_attempt_status':
            try:
                args=params.arguments or {}
                body=await jobs.wait(args.get('attempt_id',''),args.get('wait_seconds',60))
                if body.get('status')=='finished':
                    return types.CallToolResult.model_validate(body['result'])
                return _result(body)
            except AdapterError as error:
                return _result({'status':'stopped','failure_type':error.code},error=True)
        if params.name=='execute_grasp_attempt' and not internal_attempt.get():
            args=dict(params.arguments or {})
            identity=args.pop('attempt_id','')
            async def operation():
                token=internal_attempt.set(True)
                try:
                    return await call_tool_impl(context,params.model_copy(update={'arguments':args}))
                finally:internal_attempt.reset(token)
            try:return _result(jobs.start(identity,operation))
            except AdapterError as error:
                return _result({'status':'stopped','failure_type':error.code},error=True)
        if (not internal_attempt.get() and params.name in ('execute_skill','prepare_skill_execution')
                and (jobs.directory/'active.json').exists()):
            return _result({'status':'stopped','failure_type':'attempt_busy'},error=True)
        try:
            resolved_arguments=run_context.resolve(params.name,params.arguments or {}) if run_context else params.arguments or {}
        except AdapterError as error:
            return _result({'error':{'code':error.code,'message':error.message}},error=True)
        # Task-augmented execution/input continuations are not adapter features.
        if params.task is not None or params.input_responses is not None or params.request_state is not None:
            return _result({"error": {"code": "unsupported_request",
                                      "message": "Only immediate self-inspection is supported."}}, error=True)
        if preparation is not None and params.name=='prepare_skill_execution':
            try:
                body=await anyio.to_thread.run_sync(partial(preparation.call,resolved_arguments),limiter=limiter)
                if run_context:run_context.record(params.name,resolved_arguments,body)
                return _result(body,error=body.get('status') not in ('prepared','target_review'))
            except AdapterError as error:
                return _result({'status':'rejected','error':{'code':error.code,'message':error.message}},error=True)
            except Exception:
                return _result({'status':'rejected','error':{'code':'preparation_failed','message':'No execution requested.'}},error=True)
        if preparation is not None and params.name == 'execute_grasp_attempt':
            if resolved_arguments.get('skill') not in ('approach','visual_align','grasp','lift'):
                return _result({'status':'stopped','failure_type':'invalid_attempt_skill',
                    'next_step':'For move_to_observation_pose use prepare_skill_execution then execute_skill. Start this tool with approach only after the observation-pose receipt, current local target assessment and geometry preview.'},error=True)
            from .continuous_attempt import run_attempt, STAGES
            # StageEvidence independently verifies hashes, driver identity and
            # the unchanged retained reference before any stage is skipped.
            completed=[]
            if skill_reader is None:
                return _result({'status':'stopped','failure_type':'stage_evidence_required'})
            if skill_reader is not None:
                stage=skill_reader.stage_evidence.current(observations.store.get(resolved_arguments['snapshot_id']))
                phase=stage.get('phase')
                counts={'local':0,'approached':1,'aligned':2,'closed':3,'lifted':4}
                if phase not in counts:
                    return _result({'status':'stopped','failure_type':'actual_stage_unconfirmed',
                        'stage':stage,'next_step':'Read current stage evidence. From global, establish D415 target visibility with get_available_skills, then prepare/execute move_to_observation_pose. Unknown/interrupted execution requires original reference reconciliation; do not replay.'})
                completed=list(STAGES[:counts[phase]])
                if len(completed)==4 or STAGES[len(completed)]!=resolved_arguments['skill']:
                    return _result({'status':'stopped','failure_type':'requested_stage_mismatch',
                                    'completed_skills':completed})
            latest={'images':[], 'receipt':None, 'transition':None}
            async def invoke(name,arguments):
                result=await call_tool_impl(context,params.model_copy(update={'name':name,'arguments':arguments}))
                images=[c for c in result.content if getattr(c,'type',None)=='image']
                if images:latest['images']=images
                return result.structured_content or {}
            async def prepare_stage(skill,parent,receipt):
                if receipt is None:
                    args=dict(resolved_arguments)
                else:
                    post=receipt.get('post_motion_observation') or {}
                    if not post.get('snapshot_id'):
                        return {'status':'stopped','failure_type':'fresh_observation_missing'}
                    gate = latest.get('transition') or {}
                    if (gate.get('auto') is not True or gate.get('next_skill') != skill
                            or gate.get('snapshot_id') != post['snapshot_id']
                            or gate.get('parent_bundle_id') != parent):
                        return {'status':'needs_agent_decision','failure_type':'current_transition_assessment_required'}
                    args={'skill':skill,'snapshot_id':post['snapshot_id'],'parent_bundle_id':parent,
                          'assessment':gate['assessment']}
                body=await invoke('prepare_skill_execution',args)
                if body.get('status')=='prepared':return body['result']['bundle_id']
                error=body.get('error') or {}
                error_code=error.get('code') if isinstance(error,dict) else error
                error_message=error.get('message') if isinstance(error,dict) else error
                return {'status':'needs_agent_decision','failed_skill':skill,
                        'failure_type':body.get('failure_reason') or error_code or 'current_evidence_review_required',
                        'next_step':body.get('next_step') or error_message,
                        'preparation':body}
            first_prepare_start=time.monotonic()
            first=await prepare_stage(resolved_arguments['skill'],None,None)
            first_prepare_s=time.monotonic()-first_prepare_start
            if not isinstance(first,str):return _result(first)
            async def execute_stage(skill,bundle):
                receipt=await invoke('execute_skill',{'skill':skill,'bundle_id':bundle})
                latest['receipt']=receipt
                return receipt
            async def run_callbacks():
                def prepare_cb(*args):return anyio.from_thread.run(prepare_stage,*args)
                def execute_cb(*args):return anyio.from_thread.run(execute_stage,*args)
                def assess_stage(next_skill, receipt):
                    from .continuation_review import review_transition
                    gate = review_transition(next_skill, receipt, observations.store,
                                             skill_reader.stage_evidence, preparation)
                    latest['transition'] = gate
                    return gate
                return await anyio.to_thread.run_sync(partial(run_attempt,start_bundle=first,
                    prepare=prepare_cb,execute=execute_cb,assess=assess_stage,
                    completed_skills=completed),limiter=limiter)
            body=await run_callbacks()
            body['initial_preparation_s']=first_prepare_s
            body['stage_result']=latest['receipt']
            body.pop('receipts',None)
            # A completed robot stop is domain data, not an MCP transport failure.
            return _result(body,extra=latest['images'])
        if skill_execution is not None and params.name == 'execute_skill':
            try:
                lift_before=None
                if resolved_arguments.get('skill')=='lift' and run_context:
                    sid=run_context.prepared_snapshots.get('lift')
                    if sid:
                        try:lift_before=observations.store.get(sid)
                        except AdapterError:pass
                body = await anyio.to_thread.run_sync(partial(skill_execution.call, resolved_arguments), limiter=limiter)
                # V2 exposes a compact continuation decision while preserving
                # the original executor receipt and status unchanged.
                from .attempt_result import classify as classify_attempt_result
                body['attempt_decision'] = classify_attempt_result(
                    body, completed_skills=[])
                if run_context:run_context.record(params.name,resolved_arguments,body)
                extra=[]
                if body.get('status')=='succeeded' and skill_execution.armed and observations is not None:
                    try:
                        post,extra=await anyio.to_thread.run_sync(
                            partial(observations.call,'get_robot_snapshot',{'detail':'decision',
                                    'reference_bundle_id':resolved_arguments['bundle_id']}),limiter=limiter)
                        body['post_motion_observation']=post
                        if skill_reader is not None:
                            body['next_skill_context']=await anyio.to_thread.run_sync(
                                partial(skill_reader.call,'get_available_skills',{'snapshot_id':post['snapshot_id']}),limiter=limiter)
                        if resolved_arguments.get('skill')=='lift':
                            if lift_before is not None:
                                from .lift_verification import evidence as lift_evidence
                                lift_after=observations.store.get(post['snapshot_id'])
                                try:
                                    body['lift_verification_evidence']=await anyio.to_thread.run_sync(partial(lift_evidence,lift_before,lift_after),limiter=limiter)
                                except Exception:
                                    body['lift_verification_evidence']={'result':'uncertain','missing':['RGB-D evidence computation failed'],'physical_execution_result_unchanged':True}
                            else:
                                body['lift_verification_evidence']={'result':'uncertain','missing':['pre-lift prepared snapshot unavailable']}
                            body['verification_required']='Judge grasp_confirmed/grasp_failed/uncertain using the evidence and images; motion completion is not object lift.'
                        body['next_step']='Use this post-motion snapshot and the confirmed executor receipt to decide the next skill in the same task. Motion completion alone is not grasp success.'
                    except Exception:
                        body['post_motion_observation']={'valid':False,'error':'post_motion_observation_unavailable'}
                        body['next_step']='Acquire a new observation; do not retry the consumed motion bundle.'
                if body.get('status')=='succeeded':
                    # Full execution evidence remains in the immutable bundle.
                    keep=('attempt_decision','skill','bundle_id','status','motion_completed','object_grasp_confirmed','task_success',
                          'evidence','artifacts','elapsed_seconds','mcp_execution_armed','observation_stage_receipt',
                          'post_motion_observation','next_skill_context','lift_verification_evidence','verification_required','next_step')
                    body={k:v for k,v in body.items() if k in keep}
                return _result(body,extra=extra,error=body.get('status')=='rejected')
            except AdapterError as error:
                return _result({'status':'rejected','error':{'code':error.code,'message':error.message}},error=True)
            except Exception:
                return _result({'status':'unknown','error':{'code':'execution_unconfirmed','message':'Inspect the execution record; do not automatically retry.'}},error=True)
        if observations is not None and params.name in OBSERVATION_TOOL_NAMES:
            try:
                # Synchronous socket I/O and JPEG/depth decoding never run on the
                # protocol event loop. Worker count and network timeouts are bounded.
                body, extra = await anyio.to_thread.run_sync(
                    partial(observations.call, params.name, resolved_arguments), limiter=limiter)
                return _result(body, extra=extra, error=not body["valid"])
            except AdapterError as error:
                return _result({"source": "robot_bridge", "valid": False, "verified": False,
                                "freshness": "unknown", "error": {"code": error.code, "message": error.message}}, error=True)
            except Exception:
                LOGGER.error("Observation request failed (internal_error).")
                return _result({"valid": False, "error": {"code": "internal_error",
                                                          "message": "Observation request failed."}}, error=True)
        if replay_reader is not None and params.name == "get_replay_observation":
            try:
                body, extra = await anyio.to_thread.run_sync(
                    partial(replay_reader.call, params.arguments or {}), limiter=limiter)
                return _result(body, extra=extra, error=not body["valid"])
            except AdapterError as error:
                return _result({"valid": False, "error": {"code": error.code, "message": error.message}}, error=True)
            except Exception:
                return _result({"valid": False, "error": {"code": "invalid_replay", "message": "Historical evidence unavailable."}}, error=True)
        if skill_reader is not None and params.name in ("get_available_skills", "validate_skill_proposal"):
            try:
                if params.name=='validate_skill_proposal' and 'state_version' not in resolved_arguments:
                    current_catalog=skill_reader.call('get_available_skills',{'snapshot_id':resolved_arguments['snapshot_id']})
                    resolved_arguments['state_version']=current_catalog['state_version']
                return _result(skill_reader.call(params.name, resolved_arguments))
            except AdapterError as error:
                return _result({"valid": False, "error": {"code": error.code, "message": error.message}}, error=True)
            except Exception:
                return _result({"valid": False, "error": {"code": "internal_error", "message": "Skill query failed."}}, error=True)
        if grasp_preview is not None and params.name in ("prepare_grasp_preview", "check_grasp_plan"):
            try:
                body = await anyio.to_thread.run_sync(partial(grasp_preview.call, params.name, resolved_arguments), limiter=limiter)
                if params.name=='prepare_grasp_preview' and body.get('candidates'):
                    # Full poses stay in GraspPreview.previews and are persisted
                    # by production preparation; the model chooses semantics.
                    body={**body,'candidates':[{k:v for k,v in c.items() if k not in ('key_tcp_poses','rotation_base_tcp')} for c in body['candidates']],
                          'candidate_geometry_location':'Full six-dimensional poses retained under preview_id; production preparation uses originals.'}
                return _result(body, error=not body["valid"])
            except AdapterError as error:
                return _result({"valid":False,"error":{"code":error.code,"message":error.message}},error=True)
            except Exception:
                return _result({"valid":False,"error":{"code":"preview_internal_error","message":"Preview failed without execution."}},error=True)
        result = dispatch_tool(params.name, params.arguments)
        if observations is not None and not result.is_error:
            body = result.structured_content
            body["stage"] = "3.5" if grasp_preview is not None else "3.4" if skill_reader is not None else "3.2"
            if params.name == "get_adapter_status":
                body.update(loaded_source_sha256=LOADED_SOURCE_SHA256,
                            bridge_enabled=True, robot_connected=None, robot_data_available=None,
                            robot_state="not_queried_by_status_tool",
                            last_read_had_valid_components=observations.last_read_succeeded,
                            connection_status="not_checked" if observations.last_read_succeeded is None
                            else "last_read_succeeded" if observations.last_read_succeeded else "last_read_failed")
            else:
                body["tools"] += list(OBSERVATION_TOOL_NAMES)
                body["supported"] += ["fixed_loopback_get", "observation_snapshot_cache", "depth_resources"]
                body["denied"] = [d for d in body["denied"] if d not in ("http_requests", "network_access")]
                body["denied"] += ["arbitrary_http_requests", "non_bridge_network_access"]
                body["resources"] = ["captured_depth_f32le"]
                body["robot_bridge_connected"] = None
                body["last_read_had_valid_components"] = observations.last_read_succeeded
            if skill_reader is not None:
                body["execution_authorized"] = False
                if params.name == "get_adapter_capabilities":
                    body["tools"] += ["get_available_skills", "validate_skill_proposal"]
                    if replay_reader is not None:
                        body["tools"].append("get_replay_observation")
                    body["supported"] += ["readonly_skill_graph_queries", "proposal_validation_without_execution"]
            if grasp_preview is not None and params.name == "get_adapter_capabilities":
                body["tools"] += ["prepare_grasp_preview","check_grasp_plan"]
                body["supported"] += ["pure_geometry_preview","private_domain_moveit_check"]
            if skill_execution is not None:
                body['execution_armed']=skill_execution.armed
                if params.name == 'get_adapter_capabilities':
                    body['tools'] += ['execute_skill','execute_grasp_attempt','get_grasp_attempt_status']
                    if preparation is not None:body['tools'].append('prepare_skill_execution')
                    body['supported'] += ['existing_guarded_approach_bundle_execution','persisted_continuous_grasp_attempt_with_current_evidence']
                    if skill_execution.armed:
                        body['denied']=[x for x in body['denied'] if x not in ('robot_motion','trajectory_execution','skill_execution')]
            return _result(body)
        return result

    async def list_resources(context, params):
        return types.ListResourcesResult(resources=[])

    async def read_resource(context, params):
        from mcp.shared.exceptions import MCPError
        try:
            return observations.read_resource(str(params.uri))
        except AdapterError as error:
            raise MCPError(types.ErrorData(code=-32602, message=error.message)) from None

    async def call_tool(context,params):
        start=time.monotonic()
        result=await call_tool_impl(context,params)
        end=time.monotonic()
        try:timing.record(params.name,params.arguments or {},start,end,result)
        except OSError:LOGGER.warning('Task timing record unavailable.')
        return result

    limiter = anyio.CapacityLimiter(2)
    server = Server("openarm-readonly", version=__version__,
                    on_list_tools=list_tools, on_call_tool=call_tool,
                    on_list_resources=list_resources if observations is not None else None,
                    on_read_resource=read_resource if observations is not None else None)
    server.add_request_handler("tools/call", _SafeToolParams, call_tool)
    return server


async def serve(observations=None, skill_reader=None, replay_reader=None, grasp_preview=None, skill_execution=None):
    server = create_server(observations, skill_reader, replay_reader, grasp_preview, skill_execution)
    async with stdio_server() as (read_stream, write_stream):
        # The SDK owns a private wire descriptor. Also redirect Python's stream
        # object: buffered print() output must not flush to restored fd 1 on exit.
        with redirect_stdout(sys.stderr):
            await server.run(read_stream, write_stream, server.create_initialization_options())


def main(argv=None):
    parser = _StderrParser(description=__doc__)
    parser.add_argument("--config", type=Path, help="Optional adapter-local TOML file")
    parser.add_argument("--bridge", action="store_true", help="Enable only the fixed loopback RobotBridge GET reader")
    parser.add_argument("--skills", action="store_true", help="Enable read-only existing Skill Graph projection (requires --bridge)")
    parser.add_argument("--replay", action="store_true", help="Enable fixed sealed historical cases (requires --skills)")
    parser.add_argument("--grasp-preview",action="store_true",help="Enable geometry and isolated plan checks (requires --bridge)")
    parser.add_argument('--skill-execution',action='store_true',help='Expose fixed execute_skill; validates only unless separately armed')
    parser.add_argument('--arm-skill-execution',action='store_true',help='Operator-confirmed live session only; use existing guarded executor')
    args = parser.parse_args(argv)
    try:
        config = load_config(args.config)
    except ConfigError:
        sys.stderr.write("ERROR openarm_mcp: Invalid adapter configuration.\n")
        return 2
    configure_logging(config)
    observations = None
    if args.bridge or config.bridge_enabled:
        try:
            from .observation_decode import preload_decoder
            from .observation_tools import ObservationTools
            preload_decoder()
            observations = ObservationTools()
        except Exception:
            LOGGER.error("Observation reader initialization failed.")
            return 2
    skill_reader = None
    if args.skills:
        if observations is None:
            LOGGER.error("Skill queries require the observation cache.")
            return 2
        try:
            from .skill_reader import SkillReader
            skill_reader = SkillReader(observations.store)
        except Exception:
            LOGGER.error("Read-only skill query initialization failed.")
            return 2
    replay_reader = None
    if args.replay:
        if skill_reader is None:
            LOGGER.error("Replay requires read-only skill queries.")
            return 2
        try:
            from .replay_reader import ReplayReader
            replay_reader = ReplayReader(observations.store)
        except Exception:
            LOGGER.error("Fixed replay reader initialization failed.")
            return 2
    grasp_preview = None
    if args.grasp_preview:
        if observations is None:
            LOGGER.error("Geometry preview requires observation cache.")
            return 2
        try:
            from .grasp_preview import GraspPreview
            grasp_preview = GraspPreview(observations.store)
            from .state_evidence import StateEvidence
            observations.state_evidence = StateEvidence(grasp_preview.model, grasp_preview.calibration_reference)
            from .decision_evidence import DecisionEvidence
            observations.decision_evidence = DecisionEvidence(grasp_preview)
        except Exception:
            LOGGER.error("Pure geometry initialization failed.")
            return 2
    skill_execution = None
    if args.arm_skill_execution and not args.skill_execution:
        LOGGER.error('Arming requires the explicit skill interface.')
        return 2
    if args.skill_execution:
        from .skill_execution import SkillExecution
        skill_execution=SkillExecution(armed=args.arm_skill_execution)
    install_readonly_boundary()
    LOGGER.info("Starting stage 3.5 pure geometry/private planning server." if grasp_preview is not None else
                "Starting stage 3.4 read-only proposal server." if skill_reader is not None else
                "Starting stage 3.2 fixed-GET observation server." if observations is not None
                else "Starting stage 3.1 stdio self-inspection server; no robot backend.")
    try:
        anyio.run(serve, observations, skill_reader, replay_reader, grasp_preview, skill_execution)
    except KeyboardInterrupt:
        pass
    except Exception:
        LOGGER.error("Server stopped (internal_error).")
        return 1
    finally:
        LOGGER.info("Stdio server stopped.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
