"""Fixed continuation skills over existing guarded actuators. No model coordinates.

Preparation is program-side only. It derives goals from the admitted parent
candidate and binds the latest original execution receipt and visual decision.
No physical success is inferred from a model proposal or a contact candidate.
"""
from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import time

ROOT=Path(__file__).resolve().parents[3]
BASE=ROOT/'integrations/codex_openarm_mcp/runtime/skills'
SKILLS=('visual_align','grasp','lift')
STAGES={'visual_align':'approached','grasp':'aligned','lift':'closed'}
ENV_KEYS={'AMENT_PREFIX_PATH','COLCON_PREFIX_PATH','CMAKE_PREFIX_PATH','LD_LIBRARY_PATH',
          'PYTHONPATH','ROS_DISTRO','ROS_VERSION','ROS_PYTHON_VERSION','ROS_DOMAIN_ID',
          'ROS_LOCALHOST_ONLY','RMW_IMPLEMENTATION'}


def arrival_position_tolerance_mm():
    from runner import arrival_position_tolerance_mm as current_policy
    return current_policy()


def require_face_aligned_candidate(candidate):
    if candidate.get('face_alignment',{}).get('policy')!='opposing_box_faces_v2':
        raise ValueError('grasp_geometry_revision_changed; old candidate must be regenerated and replanned with opposing_box_faces_v2')


def read(path):
    path=Path(path)
    if path.is_symlink() or path.stat().st_size>2*1024*1024:raise ValueError('invalid_continuation_file')
    return json.loads(path.read_text())


def digest(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def prepare_bundle(directory,*,skill,parent_bundle_id,snapshot,assessment,facts):
    """No robot I/O. Caller must obtain the Agent assessment from actual images.

    facts are the original graph/readiness evidence, not an authorization token.
    Runtime independently checks stage identity, driver and retained continuity.
    """
    from openarm_agent.skill_graph import grasp_cycle_choices,grasp_admission
    from openarm_mcp.stage_evidence import StageEvidence
    import re
    if skill not in SKILLS or not re.fullmatch(r'[a-zA-Z0-9_-]{1,80}',parent_bundle_id):raise ValueError('invalid_continuation_skill_or_parent')
    directory=Path(directory).absolute()
    if directory.parent.resolve()!=BASE.resolve() or directory.exists():raise ValueError('new_program_bundle_required')
    parent=BASE/parent_bundle_id
    manifest=read(parent/'bundle.json')
    stage=StageEvidence().current(snapshot)
    from openarm_mcp.recovery import admission_phase
    logical_phase=admission_phase(stage,skill)
    if logical_phase!=STAGES[skill] or stage.get('snapshot_incompatible'):raise ValueError('confirmed_previous_stage_required')
    if stage.get('receipt',{}).get('bundle_id')!=parent_bundle_id:raise ValueError('current_parent_receipt_required')
    if skill not in [s.value for s in grasp_cycle_choices(logical_phase,facts)]:raise ValueError('original_skill_graph_rejected')
    frames=snapshot['frames'];revisions={c:f.get('revision') for c,f in frames.items()}
    if (type(assessment) is not dict or assessment.get('revisions')!=revisions
        or assessment.get('target_still_applicable') is not True
        or not assessment.get('reason') or any(f.get('source')!='robot_bridge' for f in frames.values())):
        raise ValueError('current_snapshot_visual_assessment_required')
    if skill=='grasp':
        ok,reason=grasp_admission(revision=revisions.get('d435'),readiness=facts.get('readiness',{}),closure_state=facts.get('closure_state','unknown'))
        if not ok:raise ValueError(reason)
        if assessment.get('grasp_ready') is not True:raise ValueError('original_closing_admission_required: grasp_ready must be true from actual evidence')
        if 'concrete_blockers' not in assessment:raise ValueError('original_closing_admission_required: missing concrete_blockers; explicitly enumerate actual blockers or submit [] only when your evidence review found none')
        if assessment['concrete_blockers']!=[]:raise ValueError('original_closing_admission_required: concrete blockers remain')
    # Follow only the fixed, hash-bound program lineage back to the chosen grasp.
    if manifest.get('continuation'):
        path=parent/'continuation.json'
        if digest(path)!=manifest['sha256']['continuation']:raise ValueError('parent_spec_hash_mismatch')
        candidate=read(path)['candidate']
    else:
        path=parent/'opening_preparation.json'
        if digest(path)!=manifest['sha256'].get('opening_preparation'):raise ValueError('parent_geometry_missing_or_changed')
        candidate=read(path)['candidate']
    require_face_aligned_candidate(candidate)
    revision=revisions.get('d435')
    if not revision:raise ValueError('wrist_revision_required')
    spec={'skill':skill,'candidate':candidate,'parent_bundle_id':parent_bundle_id,
          'parent_manifest_sha256':digest(parent/'bundle.json'),'stage_token':stage['stage_token'],
          'assessment':deepcopy(assessment),'revisions':revisions,
          'driver_pid':manifest['driver_pid'],'decided_unix_ns':time.time_ns(),
          'prior_stage_completed_unix_ns':stage.get('receipt',{}).get('completed_unix_ns'),
          'motion_seconds':alignment_motion_seconds(stage) if skill=='visual_align' else 24}
    directory.mkdir()
    (directory/'continuation.json').write_text(json.dumps(spec,indent=2))
    env={k:v for k,v in os.environ.items() if k in ENV_KEYS}
    # Use the already verified parent's ROS environment when preparation is run
    # from a non-ROS CLI. Do not synthesize library paths or modify global config.
    if 'LD_LIBRARY_PATH' not in env:
        ep=parent/'ros_environment.json'
        if digest(ep)!=manifest['sha256'].get('ros_environment'):raise ValueError('parent_ros_environment_mismatch')
        env=read(ep)
    (directory/'ros_environment.json').write_text(json.dumps(env,indent=2))
    result={'skill':skill,'continuation':True,'source':'current_robot_planning','replay':False,
            'phase':logical_phase,'source_phase':stage['phase'],'evidence':deepcopy(facts),'driver_pid':manifest['driver_pid'],
            'revision':revision,'sha256':{n:digest(directory/(n+'.json')) for n in ('continuation','ros_environment')}}
    (directory/'bundle.json').write_text(json.dumps(result,indent=2))
    return {'bundle_id':directory.name,'skill':skill,'executed':False,'requires_runtime_revalidation':True,
            'stage_token':stage['stage_token'],'phase':logical_phase,'source_phase':stage['phase'],'evidence':deepcopy(facts)}


def load(directory,skill):
    from openarm_agent.skill_graph import grasp_cycle_choices,grasp_admission
    manifest=read(directory/'bundle.json')
    if (manifest.get('skill')!=skill or skill not in SKILLS or manifest.get('continuation') is not True
        or manifest.get('source')!='current_robot_planning' or manifest.get('replay') is not False):raise ValueError('invalid_continuation_manifest')
    for n in ('continuation','ros_environment'):
        if digest(directory/(n+'.json'))!=manifest['sha256'][n]:raise ValueError('continuation_hash_mismatch')
    if 'prepared_correction' in manifest['sha256']:
        path=directory/'prepared_correction/prepared.json'
        if path.is_symlink() or digest(path)!=manifest['sha256']['prepared_correction']:raise ValueError('prepared_correction_hash_mismatch')
    spec=read(directory/'continuation.json')
    require_face_aligned_candidate(spec['candidate'])
    if (spec.get('skill')!=skill or spec.get('driver_pid')!=manifest.get('driver_pid')
        or type(manifest.get('driver_pid')) is not int):raise ValueError('continuation_identity_mismatch')
    if manifest.get('phase')!=STAGES[skill] or skill not in [s.value for s in grasp_cycle_choices(manifest['phase'],manifest['evidence'])]:raise ValueError('original_skill_graph_rejected')
    if skill=='grasp':
        ok,reason=grasp_admission(revision=manifest['revision'],readiness=manifest['evidence'].get('readiness',{}),closure_state=manifest['evidence'].get('closure_state','unknown'))
        if not ok:raise ValueError(reason)
    return manifest,spec


def dispatch(skill,spec,manifest,*,reader,actuators,context,carried_scene_check):
    """Injectable orchestration: original actuators own all physical guards."""
    actual=reader()
    if actual['driver_pid']!=manifest['driver_pid']:return {'status':'failed','error':'current_driver_identity_mismatch'}
    if skill=='visual_align':
        return actuators.final_approach({'final_approach':{'goal':spec['candidate']['key_tcp_poses']['grasp'],'motion_seconds':spec.get('reference_motion_seconds_seed',spec.get('motion_seconds',8)),
            'adaptive_timing':True}},context)
    if skill=='grasp':
        context['request']['parameters']={'grasp_ready':spec['assessment'].get('grasp_ready'),
            'concrete_blockers':spec['assessment'].get('concrete_blockers')}
        context['request']['decided_unix_ns']=spec['decided_unix_ns']
        return actuators.close({},context)
    # Reuse confirmed persistent scene lifecycle. Contact_candidate alone does
    # not authorize lying to SceneManager.attach(grasp_confirmed=True). If the
    # existing scene cannot represent the carried object, return the reason.
    carried_scene_check(actual,spec)
    return actuators.final_approach({'final_approach':{'goal':spec['candidate'].get('verification_lift_goal',spec['candidate']['key_tcp_poses']['lift']),'motion_seconds':spec.get('reference_motion_seconds_seed',spec.get('motion_seconds',24)),
        'adaptive_timing':True,'verification_lift':True,'endpoint_hint':spec['candidate'].get('nominal_lift_hint',{}).get('endpoint_rad')}},context)


def hardware(skill,spec,manifest,out):
    import rclpy
    from controllers.serial_chain_kinematics import SerialChainKinematics
    from task_runtime.runtime_reader import PassiveRuntimeReader
    from task_runtime.subprocess_adapter import ExistingCommand,ExistingActuators,ExistingFrozenCorrection
    from scene.ros_backend import MoveItSceneBackend
    if skill=='lift':
        from execute_moveit_then_pose6d import HardwareHooks
        from support_departure import install_for_lift
        install_for_lift(HardwareHooks)
    rclpy.init();node=rclpy.create_node('codex_original_continuation');reader=None
    try:
        model=SerialChainKinematics.from_urdf_file(ROOT/'generated/v10_bimanual_stock_gravity.urdf','right')
        reader=PassiveRuntimeReader(node,model,ROOT/'generated/stage3_gripper_measured_start_v2_20261130/staging/manifest.json',root=ROOT,bus='can0',read_timeout_s=4.)
        # Existing acceptance values from the original successful lift script.
        correction=ExistingFrozenCorrection(ROOT,out,model,reader,config=ROOT/'config/moveit_pose6d_frozen.yaml',
            binary=ROOT/'generated/pose6d_runtime/build/cartesian_outer_loop',
            acceptance={'position_tolerance_mm':arrival_position_tolerance_mm(),'orientation_tolerance_deg':1.})
        actuators=ExistingActuators(ExistingCommand(ROOT,out),reader,correction)
        def carried(actual,spec):
            scene=MoveItSceneBackend(node,timeout_sec=4.).read()
            require_carried_scene(scene)
        context={'request':{'request_id':out.parent.name,'parameters':{},
                 'prior_stage_completed_unix_ns':spec.get('prior_stage_completed_unix_ns')},'results':[],
                 'state':{'robot':reader()}}
        if 'prepared_correction' in manifest['sha256']:
            context['prepared_correction']=BASE/out.parent.name/'prepared_correction'
        return dispatch(skill,spec,manifest,reader=reader,actuators=actuators,context=context,carried_scene_check=carried)
    finally:
        if reader:reader.close()
        node.destroy_node();rclpy.shutdown()


def run(bundle_id,skill,*,execute=False):
    import re
    from openarm_mcp.stage_evidence import StageEvidence
    from runner import apply_environment
    result={'skill':skill,'bundle_id':bundle_id,'status':'rejected','execution_requested':execute,
            'motion_completed':False,'object_grasp_confirmed':False,'task_success':False}
    try:
        if not re.fullmatch(r'[a-zA-Z0-9_-]{1,80}',bundle_id):raise ValueError('invalid_bundle_id')
        directory=(BASE/bundle_id).resolve()
        if not directory.is_relative_to(BASE.resolve()):raise ValueError('bundle_path_denied')
        manifest,spec=load(directory,skill);apply_environment(directory,manifest)
        result.update(file_validation_pass=True,observation_revision=manifest['revision'])
        if not execute:return {**result,'status':'validated_not_executed','hardware_calls':0}
        StageEvidence().require_resolved_release(manifest['driver_pid'])
        stage=StageEvidence().current()
        from openarm_mcp.recovery import admission_phase
        if admission_phase(stage,skill)!=STAGES[skill] or stage['stage_token']!=spec['stage_token']:raise ValueError('current_stage_or_reference_changed')
        parent=(BASE/spec['parent_bundle_id']).resolve()
        if (not parent.is_relative_to(BASE.resolve()) or parent.name!=stage['receipt']['bundle_id']
            or digest(parent/'bundle.json')!=spec['parent_manifest_sha256']):raise ValueError('current_parent_changed')
        with (directory/'mcp_execution_claim.json').open('x') as f:json.dump({'started_unix_ns':time.time_ns()},f)
        out=directory/'execution';out.mkdir()
        from contextlib import redirect_stdout
        import sys
        with redirect_stdout(sys.stderr):response=hardware(skill,spec,manifest,out)
        if skill=='grasp' and response.get('status')=='succeeded' and response.get('evidence',{}).get('outcome',{}).get('state')!='contact_candidate':
            response={**response,'status':'uncertain','error':'closure_did_not_confirm_contact_candidate'}
        (out/'result.json').write_text(json.dumps(response,indent=2))
        if response.get('status')!='succeeded':
            from execution_feedback import register_interruption
            result['motion_evidence']=register_interruption(directory,manifest,response)
        result.update(status=response['status'],execution_feedback=response,
            motion_completed=skill!='grasp' and response['status']=='succeeded',
            closure_completed=skill=='grasp' and response['status']=='succeeded')
        if response['status']=='succeeded':
            from observation_pose import write_continuation_receipt
            result['stage_receipt']=write_continuation_receipt(directory,manifest,response)
        return result
    except Exception as error:
        result['failure_reason']=str(error)
        if 'directory' in locals() and (directory/'mcp_execution_claim.json').exists():result['status']='unknown'
        return result


def prepare_live(payload):
    """Fixed program producer. Read current feedback and reuse original checks.

    No action/trajectory/scene writes. Returned bundle is not execution authority.
    """
    import re
    from openarm_mcp.stage_evidence import StageEvidence
    from runner import apply_environment
    if type(payload) is not dict or set(payload)!={'skill','parent_bundle_id','snapshot','assessment','allow_scene_update'}:raise ValueError('invalid_preparation_fields')
    timing_start=time.monotonic();timings={}
    skill=payload['skill'];pid=payload['parent_bundle_id'];snapshot=payload['snapshot'];assessment=payload['assessment']
    if skill not in SKILLS or type(pid) is not str or not re.fullmatch(r'[a-zA-Z0-9_-]{1,80}',pid):raise ValueError('invalid_preparation_identity')
    parent=(BASE/pid).resolve()
    if not parent.is_relative_to(BASE.resolve()):raise ValueError('invalid_parent')
    pm=read(parent/'bundle.json');apply_environment(parent,pm)
    stage=StageEvidence().current(snapshot)
    from openarm_mcp.recovery import admission_phase
    if admission_phase(stage,skill)!=STAGES[skill] or stage.get('receipt',{}).get('bundle_id')!=pid:raise ValueError('current_parent_stage_required')
    if pm.get('continuation'):
        _,ps=load(parent,pm['skill']);candidate=ps['candidate']
    else:
        from runner import load_bundle,load_opening_preparation
        _,manifest,paths=load_bundle(pid,'approach');candidate=load_opening_preparation(parent,manifest,paths)['candidate']
    require_face_aligned_candidate(candidate)
    import rclpy
    import numpy as np
    from controllers.serial_chain_kinematics import SerialChainKinematics
    from task_runtime.runtime_reader import PassiveRuntimeReader
    from task_runtime.subprocess_adapter import ExistingFrozenCorrection
    from execute_moveit_then_pose6d import HardwareHooks
    from types import SimpleNamespace
    from scene.ros_backend import MoveItSceneBackend
    from uuid import uuid4
    out=BASE/('continuation_'+uuid4().hex);diagnostic=ROOT/'integrations/codex_openarm_mcp/runtime/preparation'/out.name
    diagnostic.mkdir(parents=True)
    rclpy.init();node=rclpy.create_node('codex_continuation_preparation');reader=None
    timings['entry_environment_imports_ros_init_s']=time.monotonic()-timing_start
    try:
        model=SerialChainKinematics.from_urdf_file(ROOT/'generated/v10_bimanual_stock_gravity.urdf','right')
        reader=PassiveRuntimeReader(node,model,ROOT/'generated/stage3_gripper_measured_start_v2_20261130/staging/manifest.json',root=ROOT,bus='can0',read_timeout_s=4.)
        actual=reader()
        timings['model_and_current_state_s']=time.monotonic()-timing_start-sum(timings.values())
        if actual['driver_pid']!=pm['driver_pid']:raise ValueError('current_driver_changed')
        facts={'actual_state_fresh':True}
        if skill in ('visual_align','lift'):
            if skill=='lift':
                scene_backend=MoveItSceneBackend(node,timeout_sec=4.)
                if payload.get('allow_scene_update') is not True:
                    raise ValueError('attachment_update_requires_armed_session')
                confirm_attachment(scene_backend,actual,assessment,diagnostic,candidate=candidate)
                attached=require_carried_scene(scene_backend.read())
                ensure_finger_touch_links(scene_backend,attached,diagnostic)
                require_carried_scene(scene_backend.read())
            timings['scene_checks_and_update_s']=time.monotonic()-timing_start-sum(timings.values())
            goal=np.array(candidate['key_tcp_poses']['grasp'] if skill=='visual_align' else candidate.get('verification_lift_goal',candidate['key_tcp_poses']['lift']))
            args=SimpleNamespace(output=diagnostic,bridge='http://127.0.0.1:18765',motion_seconds=(alignment_motion_seconds(stage) if skill=='visual_align' else 24),
                position_tolerance_mm=arrival_position_tolerance_mm(),orientation_tolerance_deg=1.,config=ROOT/'config/moveit_pose6d_frozen.yaml',
                binary=ROOT/'generated/pose6d_runtime/build/cartesian_outer_loop',check_live_corridor=True,driver_pid=actual['driver_pid'])
            args.adaptive_timing=True
            if skill=='lift':
                hint=candidate.get('nominal_lift_hint',{})
                args.endpoint_hint=hint.get('endpoint_rad')
                args.verification_lift=True
                path=hint.get('reference_path')
                if path and digest(path)==hint.get('reference_sha256'):
                    args.nominal_reference_path=path
            if skill=='lift':
                from support_departure import install_for_lift
                install_for_lift(HardwareHooks)
            h=HardwareHooks(args,goal);h.model=model;h.retained=actual['wire_q'];h.prepare(goal)
            timings['original_correction_preparation_s']=time.monotonic()-timing_start-sum(timings.values())
            facts.update(correction_target_reviewed=True,lift_path_reviewed=skill=='lift',grasp_candidate=stage['evidence'].get('grasp_candidate',False))
        else:
            facts.update(physical_jaw_placement_supported=assessment.get('grasp_ready') is True,
                closure_state='open',readiness={'revision':snapshot['frames']['d435']['revision'],
                    'two_jaw_geometry_verified':assessment.get('two_jaw_geometry_verified') is True,
                    'ready_to_close':assessment.get('grasp_ready') is True})
        result=prepare_bundle(out,skill=skill,parent_bundle_id=pid,snapshot=snapshot,assessment=assessment,facts=facts)
        if skill in ('visual_align','lift'):
            h.export_prepared(out/'prepared_correction')
            spec=read(out/'continuation.json');spec['reference_motion_seconds_seed']=spec['motion_seconds'];spec['motion_seconds']=h.a.motion_seconds
            (out/'continuation.json').write_text(json.dumps(spec,indent=2))
            manifest=read(out/'bundle.json');manifest['sha256']['continuation']=digest(out/'continuation.json')
            manifest['sha256']['prepared_correction']=digest(out/'prepared_correction/prepared.json')
            (out/'bundle.json').write_text(json.dumps(manifest,indent=2))
        timings['bundle_and_remaining_s']=time.monotonic()-timing_start-sum(timings.values())
        result['preparation_timings_s']=timings
        (diagnostic/'timings.json').write_text(json.dumps(timings,indent=2))
        (diagnostic/'result.json').write_text(json.dumps(result,indent=2));return result
    except Exception as error:
        # Preserve the original rejection, but expose its actual program evidence
        # to the same Codex session instead of forcing blind re-observation.
        return preparation_rejection(diagnostic,error)
    finally:
        if reader:reader.close()
        node.destroy_node();rclpy.shutdown()


def require_carried_scene(scene):
    """Existing world/attached identity invariant; never invent grasp success."""
    world=[o for o in scene['world']['collision_objects'] if o['id']=='current_target_red_cube']
    attached=[o for o in scene['robot_state']['attached_collision_objects'] if o['object']['id']=='current_target_red_cube']
    if world or len(attached)!=1:raise ValueError('carried_object_scene_not_confirmed; existing SceneManager attachment required, no historical table waiver')
    return attached[0]


def confirm_attachment(backend,actual,assessment,out,*,candidate=None):
    """Reuse the existing SceneManager lifecycle, never contact=>confirmed.

    Invoked only by the explicitly armed preparation session. No new touch-link
    allowance is supplied. Current world geometry and actual TCP are retained.
    """
    scene=backend.read()
    try:
        existing=require_carried_scene(scene)
    except ValueError:
        existing=None
    if existing and not (candidate or {}).get('carry_support_geometry'):
        return existing
    confirmed=assessment.get('grasp_confirmed') is True
    candidate_supported=assessment.get('candidate_carry_supported') is True
    if not confirmed:
        from openarm_mcp.stage_evidence import StageEvidence
        stage=StageEvidence().current()
        if (not candidate_supported or stage.get('phase')!='closed' or stage.get('receipt',{}).get('skill')!='grasp'):
            raise ValueError('visual_grasp_confirmation_or_receipt_bound_candidate_carry_required')
        parent=BASE/stage['receipt']['bundle_id']
        outcome=read(parent/'execution/result.json')
        if outcome.get('evidence',{}).get('outcome',{}).get('state')!='contact_candidate':
            raise ValueError('actual_contact_candidate_receipt_required')
    from scene.manager import SceneManager
    from scipy.spatial.transform import Rotation
    import numpy as np
    protected=read(ROOT/'config/scene/measured_20261130.json')['protected']
    manager=SceneManager(backend,out/'scene_state.json',protected)
    objects=[o for o in scene['world']['collision_objects'] if o['id']=='current_target_red_cube']
    if existing:
        from scene.manager import pose
        obj=deepcopy(existing['object'])
        local=np.eye(4);p=obj['pose']
        local[:3,3]=[p['position'][a] for a in 'xyz']
        local[:3,:3]=Rotation.from_quat([p['orientation'][a] for a in 'xyzw']).as_matrix()
        world_pose=np.asarray(actual['T_base_tcp'])@local
        obj['header']={'frame_id':'world'};obj['pose']=pose(world_pose)
    elif len(objects)==1:
        obj=objects[0]
    else:
        raise ValueError('current_world_target_geometry_missing_or_duplicate')
    p=obj['pose'];t=np.eye(4)
    t[:3,3]=[p['position'][a] for a in 'xyz'];t[:3,:3]=Rotation.from_quat([p['orientation'][a] for a in 'xyzw']).as_matrix()
    support=(candidate or {}).get('carry_support_geometry')
    if support:
        # Collision geometry only. Existing grasp and alignment goals stay bound
        # to the original selected candidate, never to the planning table.
        from scene.manager import pose
        surface=support['surface']
        normal=np.asarray(surface['normal_base'],float)
        major=np.asarray(surface['major_axis_base'],float)
        t[:3,:3]=np.c_[major,np.cross(normal,major),normal]
        t[:3,3]=np.asarray(surface['top_center_base_m'])-.025*normal
        obj=deepcopy(obj);obj['pose']=pose(t)
        (out/'carry_support_geometry.json').write_text(json.dumps(support,indent=2))
    revision=assessment['revisions']['d435']
    if existing:
        from scene.manager import pose
        updated=deepcopy(existing)
        updated['object']['pose']=pose(np.linalg.inv(np.asarray(actual['T_base_tcp']))@t)
        updated['object']['operation']=0
        record={'state':'ATTACHED','object':obj,'attachment':updated,
                'revision':revision,'grasp_evidence_revision':revision,'grasp_confirmed':confirmed,
                'attachment_evidence_status':'candidate_planning_hypothesis',
                'tcp_object':(np.linalg.inv(np.asarray(actual['T_base_tcp']))@t).tolist()}
        result=manager._commit(obj['id'],{'is_diff':True,
            'robot_state':{'is_diff':True,'attached_collision_objects':[updated]}},
            'attached',updated,record)
        (out/'attachment_assumption.json').write_text(json.dumps({
            'source':'same_frame_observed_support_candidate_rebind','assessment':assessment,
            'actual_tcp':actual['T_base_tcp'],'world_object':obj,'transaction':result,
            'previous_attachment':existing,'attachment_is_planning_hypothesis':True},indent=2))
        return result
    manager.update_world(obj,revision=revision)
    manager.grasp_candidate(obj['id'],actual['T_base_tcp'],t,evidence_revision=revision)
    if confirmed:
        result=manager.attach(obj['id'],grasp_confirmed=True,evidence_revision=revision,link_name='openarm_right_hand_tcp',touch_links=[])
    else:
        result=manager.attach_candidate(obj['id'],contact_candidate=True,geometry_supported=candidate_supported,
            evidence_revision=revision,link_name='openarm_right_hand_tcp',
            touch_links=['openarm_right_left_finger','openarm_right_right_finger'])
    (out/'attachment_assumption.json').write_text(json.dumps({'source':'Codex visual confirmation' if confirmed else 'receipt-bound contact candidate plus current visual/model carry hypothesis',
        'grasp_confirmed':confirmed,'attachment_is_planning_hypothesis':not confirmed,
        'assessment':assessment,'actual_tcp':actual['T_base_tcp'],'world_object':obj,
        'object_pose_source':'last world geometry; unchanged pose during closure remains a conditional assumption, not a new visual 6D measurement',
        'transaction':result},indent=2))
    return result


def ensure_finger_touch_links(backend,attached,out):
    """User-approved cube/finger contacts only. No ACM/environment allowance."""
    from copy import deepcopy
    from scene.manager import SceneManager,attachment_geometry,equivalent
    protected=read(ROOT/'config/scene/measured_20261130.json')['protected']
    manager=SceneManager(backend,out/'touch_scene_state.json',protected)
    manager._check_protected(backend.read())
    links=['openarm_right_left_finger','openarm_right_right_finger']
    if set(attached.get('touch_links',[]))-set(links):raise ValueError('unexpected_existing_target_touch_allowance')
    updated=deepcopy(attached);updated['touch_links']=links;updated['object']['operation']=0
    before=backend.read()
    if set(attached.get('touch_links',[]))!=set(links):
        if not backend.apply({'is_diff':True,'robot_state':{'is_diff':True,'attached_collision_objects':[updated]}}):
            raise ValueError('finger_touch_update_rejected')
    after=backend.read();manager._check_protected(after);actual=require_carried_scene(after)
    if not equivalent(attachment_geometry(actual),attachment_geometry(updated)):raise ValueError('finger_touch_readback_mismatch')
    (out/'finger_touch_permission.json').write_text(json.dumps({'source':'explicit user approval for carried cube against two opposing fingers only',
        'before':attached,'after':actual,'grasp_confirmed':False,'scene_before':before,'scene_after':after},indent=2))
    return actual


def alignment_motion_seconds(stage):
    """Use an explicit approved reconciliation value, never historical bundle IDs."""
    if stage.get('reference_reconciled') is True:
        from openarm_mcp.stage_evidence import RECONCILIATION
        record=read(RECONCILIATION)
        if digest(RECONCILIATION)!=stage.get('stage_token'):raise ValueError('reconciliation_version_changed')
        value=record.get('motion_seconds_override',8)
        if value not in (8,16):raise ValueError('unapproved_alignment_duration')
        return value
    return 8


def preparation_rejection(diagnostic,error):
    failure={'status':'rejected','failure_reason':str(error),'hardware_commands':0,
             'artifacts':str(diagnostic),'task_terminal':False}
    if str(error)=='visual_grasp_confirmation_or_receipt_bound_candidate_carry_required':
        failure['next_step']=('Review current visual/model evidence and actual contact_candidate receipt. '
            'If supported, submit assessment.candidate_carry_supported=true with assessment.reason; '
            'this is a candidate hypothesis, not grasp_confirmed. Otherwise report missing evidence. '
            'Original attachment geometry, support-departure and collision checks still apply.')
        failure['assessment_field']='candidate_carry_supported'
    if getattr(error,'solver_attempts',None):
        failure['solver_attempts']=error.solver_attempts
        failure['failure_scope']='finite_numerical_search_failed_not_global_unreachability_proof'
    corridor=diagnostic/'runtime_correction_corridor.json'
    if corridor.exists():
        failure['collision_evidence']=read(corridor)
        failure['next_step']='Do not repeat observations to fix a deterministic path collision. Use this contact evidence to choose an alternative candidate/strategy through existing recovery preparation, or report the concrete blocker. No collision waiver or consumed-bundle replay.'
    (diagnostic/'rejection.json').write_text(json.dumps(failure,indent=2))
    return failure
