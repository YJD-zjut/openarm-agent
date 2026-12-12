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
TOOL_DESCRIPTIONS = {
    'inspect_scene':'Read-only Scene Engine. Use snapshot_id and camera for view, pixel uv=[u,v], surface (optional footprint_m), or segment (description in English for CLIPSeg, optional pixel roi=[left,top,right,bottom] instead uses GrabCut). segment_many takes descriptions (1-4 English queries on the same snapshot and camera in one model load). Results can overlap. scene lists history. object returns measurement geometry and optional mask. relation compares two measurements. same_object_as links one instance to an earlier measurement as an unverified hypothesis. grasp_geometry uses measurement_id to fit a planar box hypothesis and preview top-down poses with paired TCP only, never an executable plan. collision is a shadow proposal only. Never infers motion or clearance.',
    'get_adapter_status':'Adapter status and loaded code hashes; does not query robot readiness.',
    'get_adapter_capabilities':'OpenArm RUA robot knowledge, frames, limits and registered capabilities; registration is not proof that hardware services are online.',
    'get_camera_image':'Read one current or explicitly cached RGB image. Forward ImageContent with image(block), not Base64 text.',
    'get_camera_depth':'Read depth metadata/resource link from one current or cached frame; depth is metres, not an object-motion verdict.',
    'get_camera_intrinsics':'Read camera intrinsics and calibration provenance; historical extrinsics remain explicitly unverified.',
    'get_robot_state':'Read actual joint/gripper feedback and encoder FK when available; cached state is not execution clearance.',
    'get_robot_snapshot':'Dual RGB-D and robot evidence, decision detail by default. full retains detailed/historical evidence. Reuse post_motion_observation. Use image(block) for ImageContent; print structuredContent once.',
    'get_available_skills':'Query optional grasp evidence; not a catalog or global gate for robot abilities. Unavailable grasp evidence does not prohibit independent execute_robot_action. Generic motion still needs current-state/holding/scene checks. Optional task assessment/proposal binds this grasp context without execution.',
    'validate_skill_proposal':'Validate an evidence-bound proposal without executing. Internal revisions/state_version are inferred when unique.',
    'get_replay_observation':'Read explicitly historical sealed RGB-D; never current robot state or motion authority. Forward ImageContent with image(block).',
    'prepare_grasp_preview':'Read-only geometry. Supply camera_name, object_id=red_cube, strategy and bbox_1000. For camera_name=auto use camera_regions.<camera>.bbox_1000 instead. When the cube visibly rests flat, include support_region_1000 (separate clear tabletop patch) and support_reason together in the same region object, or at top level for one camera. Omit both if uncertain. strategy=auto offers multiple directions including oblique. Compare pose_estimate_kind and nominal_grasp_table_mm (each finger at endpoint only, not path clearance). Never share pixel ROIs across cameras. No motion or clearance approval.',
    'check_grasp_plan':'Optional private three-stage diagnostic from preview/candidate. isolated_moveit_unavailable is not production IK failure. Never authorizes motion.',
    'prepare_skill_execution':'Prepare a guarded skill without motion. For approach, compare preview hypotheses and pass ordered candidate_ids to prioritize. Optional compare_only=true with multiple candidate_ids checks paths without creating a bundle. Otherwise first prepared path wins. Review alternative_review for untested choices when a path is unsuitable. A new approach planning request supersedes the previous approach. Review nominal_finger_table sampled distances before considering execution. For move_to_observation_pose, assess whether the taught pose is applicable (target_still_applicable and reason). Needs current D415 and an eligible reference, no object identification. snapshot/revisions/parent and a unique same-snapshot preview are bound internally. task_observation can bind your goal and per-camera visibility in this call. Unknown readiness returns review. Grasp requires assessment.grasp_ready/two_jaw_geometry_verified/concrete_blockers; hidden right pad may be model-predicted, never claimed observed. Lift: when current evidence and a real contact_candidate receipt support candidate carry, explicitly supply assessment.candidate_carry_supported=true and assessment.reason. This is not grasp_confirmed; original carry/path checks remain.',
    'execute_skill':'Execute a fresh prepared bundle with original guards. Omit bundle_id only for the latest same-skill preparation. No consumed-bundle replay. Returns new dual-camera observation; motion completion is not object success.',
    'execute_grasp_attempt':'Mature approach→visual_align→grasp→lift capability. Required skill=approach|visual_align|grasp|lift (not start_skill); assessment={target_still_applicable,reason}. For lift, evidence-supported assessment.candidate_carry_supported is distinct from grasp_confirmed. Observation-pose move is separate. Optional broad candidate search uses search_scope=task, task_constraints={"face_pairs":["major","minor"]}. First generate a current prepare_grasp_preview from visually selected ROI/strategy; a unique same-snapshot preview is bound automatically. Model supplies current assessment and constraints; program binds references. Omit attempt_id to submit/query current operation. Start a NEW action only with after_operation=the returned operation_number; repeating it returns the same successor. Explicit attempt_id remains supported. Poll current status without copying IDs. Resume at the actual incomplete skill after visual review, never replay unknown motion.',
    'get_operation_status':'Neutral query for current grasp OR basic-action operation (0..120s, default60); explicit attempt_id reads history. Same identity/lock as legacy get_grasp_attempt_status. Never starts/cancels motion. Unknown execution requires reconciliation, not replay.',
    'get_grasp_attempt_status':'Legacy name for the shared grasp/basic-action status query; prefer get_operation_status. Wait for current operation by default (0..120s, default60); explicit attempt_id queries history. Query never starts/cancels motion. Unknown owner/result requires reconciliation, not replay.',
    'execute_robot_action':'Right-arm basic actions, independent of grasp stages. Supervised E2-004/005 verified relative translations/rotations, two combined motions and empty-gripper open/close in tested configurations; workspace-wide reliability unverified. move_relative requires frame, translation_m and rotation_vector_rad: translation_m and rotation_vector_rad in base or current tcp axes (base rotation about TCP, not world origin). gripper requires gripper_command=open|close|release. Original guarded executor. Required assessment={holding_state:"empty"|"candidate"|"holding"|"unknown",reason:"current evidence"}; do not use holding:boolean. close additionally requires assessment.ready_to_close and concrete_blockers. Carrying needs current scene geometry. Uses original FK/IK/MoveIt/guards, never raw joints/CAN. Existing attachments are preserved; release needs new visual/scene reconciliation. Same operation identity rules as execute_grasp_attempt; use get_operation_status and after_operation for an explicit next action. Missing grasp evidence is not a generic-motion rejection. contact_or_empty_close_unconfirmed is object uncertainty, not unknown arm execution; reassess from current images/feedback/scene without overriding real contact/attachments/release evidence.',
}
# Captured once when the server module is loaded, for fixed-version trials.
LOADED_SOURCE_SHA256 = {
    name: hashlib.sha256(Path(__file__).with_name(name).read_bytes()).hexdigest()
    for name in ('server.py', 'continuation_review.py', 'continuous_attempt.py', 'skill_preparation.py','robot_actions.py','attempt_jobs.py','run_context.py')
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


def create_server(observations=None, skill_reader=None, replay_reader=None, grasp_preview=None, skill_execution=None,robot_actions=None):
    scene = None
    if observations is not None and getattr(observations, 'scene_enabled', False) is True:
        from .scene_engine import SceneEngine, schema as scene_schema, model_schema as scene_model_schema
        scene = SceneEngine(observations.store, observations.scene_calibration)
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
    def job_result(body):
        if body.get('status')!='finished':return _result(body)
        result=types.CallToolResult.model_validate(body['result'])
        result.structured_content={**(result.structured_content or {}),
            **{k:body[k] for k in ('attempt_id','operation_number','task_id') if k in body}}
        return result
    async def list_tools(context, params):
        tools = [
            types.Tool(
                name=name,
                description=(""),
                input_schema={"type": "object", "properties": {}, "additionalProperties": False},
                annotations=types.ToolAnnotations(read_only_hint=True, destructive_hint=False,
                                                  idempotent_hint=True, open_world_hint=False),
            ) for name in TOOL_NAMES]
        if observations is not None:
            from .observation_tools import tool_schema
            tools.extend(types.Tool(name=name, description=(
                ""),
                input_schema=tool_schema(name),
                annotations=types.ToolAnnotations(read_only_hint=True, destructive_hint=False,
                                                  idempotent_hint=False, open_world_hint=False))
                         for name in OBSERVATION_TOOL_NAMES)
        if skill_reader is not None:
            from .skill_reader import SKILL_TOOLS, tool_schema as skill_schema
            tools.extend(types.Tool(name=name, description="",
                input_schema=skill_schema(name), annotations=types.ToolAnnotations(read_only_hint=True, destructive_hint=False))
                for name in SKILL_TOOLS)
        if replay_reader is not None:
            from .replay_reader import tool_schema as replay_schema
            tools.append(types.Tool(name="get_replay_observation", description="",
                input_schema=replay_schema(), annotations=types.ToolAnnotations(read_only_hint=True, destructive_hint=False)))
        if grasp_preview is not None:
            from .grasp_preview import TOOLS, schema
            tools.extend(types.Tool(name=name, description="",
                input_schema=schema(name), annotations=types.ToolAnnotations(read_only_hint=True,destructive_hint=False)) for name in TOOLS)
        if skill_execution is not None:
            from .skill_execution import schema as execution_schema
            from .skill_execution import continuous_schema
            tools.append(types.Tool(name='execute_skill',
                description="",
                input_schema=execution_schema(),annotations=types.ToolAnnotations(
                    read_only_hint=not skill_execution.armed,destructive_hint=skill_execution.armed,
                    idempotent_hint=not skill_execution.armed,open_world_hint=False)))
        if preparation is not None:
            from .skill_preparation import schema as preparation_schema
            attempt_schema=preparation_schema()
            attempt_schema['properties'].pop('compare_only')
            attempt_schema['properties']['search_scope'].update(enum=['selected','task'],
                description='selected limits preparation to explicit IDs; task allows other permitted candidates.')
            attempt_schema['properties']['attempt_id']={'type':'string','pattern':'^[0-9a-f]{32}$'}
            attempt_schema['properties']['after_operation']={'type':'integer','minimum':1,'description':'Explicitly start the next operation after this returned operation_number. Repeats return the same successor.'}
            status_schema={
                'type':'object','properties':{'attempt_id':{'type':'string','pattern':'^[0-9a-f]{32}$'},
                'wait_seconds':{'type':'number','minimum':0,'maximum':120,'default':60}},
                'required':[],'additionalProperties':False}
            for status_name in ('get_operation_status','get_grasp_attempt_status'):
                tools.append(types.Tool(name=status_name,description='',input_schema=status_schema,
                    annotations=types.ToolAnnotations(read_only_hint=True,destructive_hint=False)))
            attempt_schema['properties']['skill']['enum']=['approach','visual_align','grasp','lift']
            tools.append(types.Tool(name='execute_grasp_attempt',
                description="",
                input_schema=attempt_schema, annotations=types.ToolAnnotations(
                    read_only_hint=not skill_execution.armed, destructive_hint=skill_execution.armed,
                    idempotent_hint=False, open_world_hint=False)))
            tools.append(types.Tool(name='prepare_skill_execution',
                description="",
                input_schema=preparation_schema(),annotations=types.ToolAnnotations(read_only_hint=not skill_execution.armed,destructive_hint=skill_execution.armed)))
        if robot_actions is not None:
            from .robot_actions import model_schema as robot_action_schema
            action_schema=robot_action_schema()
            action_schema['properties'].update(attempt_id={'type':'string','pattern':'^[0-9a-f]{32}$'},after_operation={'type':'integer','minimum':1})
            tools.append(types.Tool(name='execute_robot_action',description='',input_schema=action_schema,
                annotations=types.ToolAnnotations(read_only_hint=not robot_actions.armed,destructive_hint=robot_actions.armed,idempotent_hint=False)))
        if scene is not None:
            tools.append(types.Tool(name='inspect_scene',description='',input_schema=scene_model_schema(),
                annotations=types.ToolAnnotations(read_only_hint=True,destructive_hint=False,
                    idempotent_hint=False,open_world_hint=False)))
        for tool in tools:
            tool.description=TOOL_DESCRIPTIONS[tool.name]
            schema=tool.input_schema
            if tool.name in ('get_available_skills','validate_skill_proposal','prepare_grasp_preview','prepare_skill_execution','execute_grasp_attempt'):
                schema['required']=[k for k in schema.get('required',[]) if k!='snapshot_id']
            if tool.name=='get_available_skills':
                schema['properties']['target_assessment']['required']=[k for k in schema['properties']['target_assessment']['required'] if k!='revision']
            if tool.name in ('prepare_grasp_preview','prepare_skill_execution','execute_grasp_attempt'):
                from .run_context import task_observation_schema
                schema['properties']['task_observation']=task_observation_schema()
            if tool.name in ('prepare_skill_execution','execute_grasp_attempt'):
                schema['properties']['assessment']['required']=[k for k in schema['properties']['assessment']['required'] if k!='revisions']
                schema['allOf']=[{'if':{'properties':{'skill':{'const':'grasp'}}},'then':{'properties':{'assessment':{'required':['grasp_ready','two_jaw_geometry_verified','concrete_blockers']}}}}]
            if tool.name=='validate_skill_proposal':schema['required']=['skill','parameters']
            if tool.name=='execute_skill':schema['required']=['skill']
        return types.ListToolsResult(tools=tools)

    async def call_tool_impl(context, params):
        if scene is not None and params.name == 'inspect_scene':
            from jsonschema import validate, ValidationError
            try:
                args = params.arguments or {}
                validate(args,scene_schema())
                body = await anyio.to_thread.run_sync(partial(scene.call,**args),limiter=limiter)
                extra = []
                if body.get('mask_png'):
                    extra.append(types.ImageContent(type='image',mime_type='image/png',data=body.pop('mask_png')))
                return _result(body,extra=extra)
            except AdapterError as error:
                return _result({'error':{'code':error.code}},error=True)
            except (ValidationError,KeyError,TypeError):
                return _result({'error':{'code':'invalid_arguments_or_missing_scene_evidence'}},error=True)
            except ValueError as error:
                return _result({'error':{'code':'scene_measurement_failed','reason':str(error)[:160]}},error=True)
            except Exception:
                return _result({'error':{'code':'scene_backend_unavailable'}},error=True)
        if params.name in ('get_operation_status','get_grasp_attempt_status'):
            try:
                args=params.arguments or {}
                body=await jobs.wait(args.get('attempt_id'),args.get('wait_seconds',60))
                return job_result(body)
            except AdapterError as error:
                return _result({'status':'stopped','failure_type':error.code},error=True)
        if params.name in ('execute_grasp_attempt','execute_robot_action') and not internal_attempt.get():
            if params.name=='execute_robot_action' and robot_actions is None:return _result({'status':'rejected','failure_type':'basic_actions_not_enabled'},error=True)
            args=dict(params.arguments or {})
            # Validate the actual advertised contract before allocating a job/lock.
            # No observation resolution, preparation or hardware call occurs here.
            from jsonschema import validate, ValidationError
            advertised=await list_tools(context, None)
            contract=next(t.input_schema for t in advertised.tools if t.name==params.name)
            if params.name=='execute_robot_action':
                from .robot_actions import schema as strict_action_schema
                strict=strict_action_schema()
                strict['properties'].update({k:contract['properties'][k] for k in ('attempt_id','after_operation')})
                contract=strict
            try:validate(args,contract)
            except ValidationError as error:
                hint=('Use skill=approach|visual_align|grasp|lift, not start_skill. '
                      if params.name=='execute_grasp_attempt' else 'Use assessment.holding_state=empty|candidate|holding|unknown and assessment.reason; not holding:boolean. ')
                if args.get('skill')=='lift':
                    hint+='For evidence-supported candidate carry use assessment.candidate_carry_supported with assessment.reason, not grasp_confirmed. '
                return _result({'status':'rejected','failure_type':'invalid_arguments',
                    'motion_attempted':False,'dispatch_state':'not_dispatched',
                    'next_step':hint+error.message},error=True)
            identity=args.pop('attempt_id',None)
            after=args.pop('after_operation',None)
            async def operation():
                token=internal_attempt.set(True)
                try:
                    return await call_tool_impl(context,params.model_copy(update={'arguments':args}))
                finally:internal_attempt.reset(token)
            try:return job_result(jobs.start_or_get(identity,operation,after))
            except AdapterError as error:
                return _result({'status':'stopped','failure_type':error.code},error=True)
        if (not internal_attempt.get() and params.name in ('execute_skill','prepare_skill_execution')
                and (jobs.directory/'active.json').exists()):
            return _result({'status':'stopped','failure_type':'attempt_busy'},error=True)
        try:
            resolved_arguments=run_context.resolve(params.name,params.arguments or {}) if run_context else params.arguments or {}
            if run_context:
                run_context.bind_observation(resolved_arguments,skill_reader)
                if params.name in ('prepare_skill_execution','execute_grasp_attempt'):
                    run_context.bind_preview(resolved_arguments)
        except AdapterError as error:
            return _result({'error':{'code':error.code,'message':error.message}},error=True)
        # Task-augmented execution/input continuations are not adapter features.
        if params.task is not None or params.input_responses is not None or params.request_state is not None:
            return _result({"error": {"code": "unsupported_request",
                                      "message": "Only immediate self-inspection is supported."}}, error=True)
        if robot_actions is not None and params.name=='execute_robot_action':
            try:
                body=await anyio.to_thread.run_sync(partial(robot_actions.call,resolved_arguments),limiter=limiter)
                extra=[]
                if body.get('motion_attempted'):
                    run_context.invalidate_manipulation()
                    if skill_reader is not None:
                        skill_reader.live_contexts.clear();skill_reader.prepared_contexts.clear()
                    if grasp_preview is not None:
                        grasp_preview.previews.clear();grasp_preview.request_cache.clear()
                    try:
                        post,extra=await anyio.to_thread.run_sync(partial(observations.call,'get_robot_snapshot',{'detail':'decision'}),limiter=limiter)
                        body['post_motion_observation']=post
                    except Exception:body['post_motion_observation']={'valid':False,'error':'post_motion_observation_unavailable'}
                return _result(body,extra=extra)
            except AdapterError as error:return _result({'status':'rejected','failure_type':error.code,'next_step':error.message},error=True)
        if preparation is not None and params.name=='prepare_skill_execution':
            try:
                if run_context and resolved_arguments.get('skill')=='approach':
                    run_context.supersede_approach(skill_reader)
                body=await anyio.to_thread.run_sync(partial(preparation.call,resolved_arguments),limiter=limiter)
                if run_context:run_context.record(params.name,resolved_arguments,body)
                return _result(body,error=body.get('status') not in ('prepared','target_review','compared'))
            except AdapterError as error:
                return _result({'status':'rejected','error':{'code':error.code,'message':error.message}},error=True)
            except Exception:
                return _result({'status':'rejected','error':{'code':'preparation_failed','message':'No execution requested.'}},error=True)
        if preparation is not None and params.name == 'execute_grasp_attempt':
            if resolved_arguments.get('skill') not in ('approach','visual_align','grasp','lift'):
                return _result({'status':'stopped','failure_type':'invalid_attempt_skill',
                    'next_step':'For move_to_observation_pose use prepare_skill_execution then execute_skill. Start this tool with approach with a verified free-view motion or observation receipt, current local target assessment and geometry preview.'},error=True)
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
                from .recovery import fresh_view
                if fresh_view(stage):counts['general']=0
                if phase not in counts:
                    return _result({'status':'stopped','failure_type':'actual_stage_unconfirmed',
                        'stage':stage,'next_step':'Read current stage evidence. Use current RGB-D and a confirmed free view or a guarded observation pose. Unknown/interrupted execution requires original reference reconciliation; do not replay.'})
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
                          'post_motion_observation','lift_verification_evidence','verification_required','next_step')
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
                body=skill_reader.call(params.name, resolved_arguments)
                body['independent_actions']={'tool':'execute_robot_action','registered':robot_actions is not None,
                    'execution_armed':bool(robot_actions and robot_actions.armed),'graph_phase_required':False,
                    'admission':'not_checked_by_this_graph_query',
                    'status_tool':'get_operation_status',
                    'meaning':'Grasp skill unavailable/stop is not a generic-motion verdict. Actual unknown execution, holding evidence and scene/physical checks remain binding.'}
                return _result(body)
            except AdapterError as error:
                return _result({"valid": False, "error": {"code": error.code, "message": error.message}}, error=True)
            except Exception:
                return _result({"valid": False, "error": {"code": "internal_error", "message": "Skill query failed."}}, error=True)
        if grasp_preview is not None and params.name in ("prepare_grasp_preview", "check_grasp_plan"):
            try:
                body = await anyio.to_thread.run_sync(partial(grasp_preview.call, params.name, resolved_arguments), limiter=limiter)
                if run_context:run_context.record(params.name,resolved_arguments,body)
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
                if scene is not None:
                    body["tools"].append("inspect_scene")
                    body["supported"].append("scene_memory_and_shadow_geometry")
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
                    body["supported"] += ["action_evidence_queries", "proposal_validation_without_execution"]
            if grasp_preview is not None and params.name == "get_adapter_capabilities":
                body["tools"] += ["prepare_grasp_preview","check_grasp_plan"]
                body["supported"] += ["pure_geometry_preview","private_domain_moveit_check"]
            if skill_execution is not None:
                body['execution_armed']=skill_execution.armed
                if robot_actions is not None and robot_actions.armed:
                    from .station_history import station_history
                    body["station_history"] = station_history()
                body['read_only']=not skill_execution.armed
                body['adapter_mode']='guarded_execution_enabled' if skill_execution.armed else 'readonly_observation'
                body['read_only_observation_transport']=True
                body['execution_authorization_scope']='This read-only status/capability call grants no motion permission; execution_armed describes the loaded guarded executor. Snapshot freshness/verified metadata is not runtime admission; the worker re-reads and validates actual state/scene before commands.'
                body['skill_graph_scope']='Evidence query describes optional grasp tools; registered basic actions are independent of grasp phases.'
                if params.name == 'get_adapter_capabilities':
                    body['tools'] += ['execute_skill','execute_grasp_attempt','get_operation_status','get_grasp_attempt_status']
                    if preparation is not None:body['tools'].append('prepare_skill_execution')
                    body['supported'] += ['existing_guarded_approach_bundle_execution','persisted_continuous_grasp_attempt_with_current_evidence']
                    if skill_execution.armed:
                        body['denied']=[x for x in body['denied'] if x not in ('robot_motion','trajectory_execution','skill_execution')]
            if robot_actions is not None and params.name=='get_adapter_capabilities':
                body['tools'].append('execute_robot_action')
                body['basic_actions_armed']=robot_actions.armed
                body['basic_action_admission']='Registered guarded worker checks actual feedback, controller ownership, retained reference and scene; no grasp-phase or target-identification requirement.'
                if robot_actions.armed:
                    body['denied']=[x for x in body['denied'] if x!='gripper_control']
                body['raw_transport_scope']='Arbitrary ROS action/service, CAN/MIT and bridge submit remain denied; registered guarded actions are the only motion route.'
                body['supported'].append('right_relative_motion_and_independent_gripper_supervised_E2_004_005_examples')
                body['basic_action_validation']={'evidence':['v25_e2_basic_actions_004_20261210','v25_e2_basic_actions_005_20261210'],
                    'scope':'Tested right-arm configurations and empty-gripper operations; workspace-wide reliability and payload transport unverified. Registration grants no current execution permission.'}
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
        if params.name in ('execute_grasp_attempt','execute_robot_action','prepare_skill_execution','execute_skill'):
            # Synchronous calls hold the shared lease to completion. Async
            # dispatch creates active.json before handing off to the job.
            with jobs.scene_access() as allowed:
                if not allowed:
                    return _result({'status':'stopped','failure_type':'scene_maintenance_pending',
                                    'motion_attempted':False},error=True)
                result=await call_tool_impl(context,params)
        else:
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


async def serve(observations=None, skill_reader=None, replay_reader=None, grasp_preview=None, skill_execution=None,robot_actions=None):
    server = create_server(observations, skill_reader, replay_reader, grasp_preview, skill_execution,robot_actions)
    async with stdio_server() as (read_stream, write_stream):
        # The SDK owns a private wire descriptor. Also redirect Python's stream
        # object: buffered print() output must not flush to restored fd 1 on exit.
        with redirect_stdout(sys.stderr):
            await server.run(read_stream, write_stream, server.create_initialization_options())


def main(argv=None):
    parser = _StderrParser(description=__doc__)
    parser.add_argument("--config", type=Path, help="Optional adapter-local TOML file")
    parser.add_argument("--bridge", action="store_true", help="Enable only the fixed loopback RobotBridge GET reader")
    parser.add_argument("--skills", action="store_true", help="Enable read-only action evidence projection (requires --bridge)")
    parser.add_argument("--replay", action="store_true", help="Enable fixed sealed historical cases (requires --skills)")
    parser.add_argument("--scene",action="store_true",help="Read-only scene engine with --bridge, independent of grasp tools")
    parser.add_argument("--grasp-preview",action="store_true",help="Enable geometry and isolated plan checks (requires --bridge)")
    parser.add_argument('--skill-execution',action='store_true',help='Expose fixed execute_skill; validates only unless separately armed')
    parser.add_argument('--arm-skill-execution',action='store_true',help='Operator-confirmed live session only; use existing guarded executor')
    parser.add_argument('--robot-actions',action='store_true',help='Expose right-arm basic actions through the same opt-in guarded worker; supervised examples exist; current action still requires runtime checks')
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
    if args.scene or grasp_preview is not None:
        if observations is None:
            LOGGER.error("Scene queries require the observation cache.")
            return 2
        from .grasp_preview import CameraCalibration
        observations.scene_calibration = grasp_preview or CameraCalibration()
        from .scene_engine import SceneEngine
        observations.scene_enabled = True
    skill_execution = None
    if args.arm_skill_execution and not args.skill_execution:
        LOGGER.error('Arming requires the explicit skill interface.')
        return 2
    if args.skill_execution:
        from .skill_execution import SkillExecution
        skill_execution=SkillExecution(armed=args.arm_skill_execution)
    robot_actions=None
    if args.robot_actions:
        if observations is None or skill_execution is None:
            LOGGER.error('Basic actions require bridge and the existing explicit skill execution interface.')
            return 2
        from .robot_actions import RobotActions
        robot_actions=RobotActions(observations.store,armed=args.arm_skill_execution)
    install_readonly_boundary()
    LOGGER.info("Starting stage 3.5 pure geometry/private planning server." if grasp_preview is not None else
                "Starting stage 3.4 read-only proposal server." if skill_reader is not None else
                "Starting stage 3.2 fixed-GET observation server." if observations is not None
                else "Starting stage 3.1 stdio self-inspection server; no robot backend.")
    try:
        anyio.run(serve, observations, skill_reader, replay_reader, grasp_preview, skill_execution,robot_actions)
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
