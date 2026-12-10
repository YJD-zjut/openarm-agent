"""Stage-independent right-arm actions over original planning and actuators.

No new control loop, gains, collision exemptions or scheduling layer. Pure
perform() is also used by offline tests; hardware() supplies real original ports.
"""
from copy import deepcopy
import hashlib,json,time
from pathlib import Path
import numpy as np
from scipy.spatial.transform import Rotation

ROOT=Path(__file__).resolve().parents[3]
BASE=ROOT/'integrations/codex_openarm_mcp/runtime/skills'
MARKER=ROOT/'integrations/codex_openarm_mcp/runtime/general_operation.json'


def relative_goal(current,translation,rotation,frame):
    from scene.manager import transform
    t=transform(current).copy();d=np.asarray(translation,float);w=np.asarray(rotation,float)
    if d.shape!=(3,) or w.shape!=(3,) or not np.isfinite(np.r_[d,w]).all():raise ValueError('finite_three_vectors_required')
    r=Rotation.from_rotvec(w).as_matrix()
    if frame=='base':t[:3,3]+=d;t[:3,:3]=r@t[:3,:3]
    elif frame=='tcp':t[:3,3]+=t[:3,:3]@d;t[:3,:3]=t[:3,:3]@r
    else:raise ValueError('unsupported_relative_frame')
    return t


def attached_right(scene):
    # Protected robot-mounted accessories are collision geometry, not payload.
    protected=json.loads((ROOT/'config/scene/measured_20261130.json').read_text())['protected']
    fixed={name for name,item in protected.items() if item.get('location')=='attached'}
    return [a for a in scene.get('robot_state',{}).get('attached_collision_objects',[])
            if a.get('link_name','').startswith('openarm_right_')
            and a.get('object',{}).get('id') not in fixed]


def perform(request,*,reader,port,actuators,backend,directory,mark,snapshot=None):
    """No graph phase or red-cube identity. Real ports retain full checks."""
    directory=Path(directory);before=reader();scene=backend.read()
    attached=attached_right(scene);assessment=request['assessment'];holding=assessment['holding_state']
    opening=request.get('gripper_command') in ('open','release')
    if holding=='unknown' and not opening:
        return {'status':'needs_agent_decision','failure_type':'holding_state_unreviewed','motion_attempted':False}
    if holding=='empty' and attached:
        return {'status':'needs_agent_decision','failure_type':'holding_scene_conflict','attached_object_ids':[a['object']['id'] for a in attached],'motion_attempted':False}
    from openarm_mcp.stage_evidence import StageEvidence
    evidence_reader=StageEvidence()
    previous,recorded=evidence_reader.general_record(before['driver_pid'])
    contact_pending=bool((recorded or {}).get('contact_candidate_pending') or
                         (recorded or {}).get('gripper_outcome')=='contact_candidate')
    stage=evidence_reader.current()
    if stage.get('phase')=='unknown':
        return {'status':'stopped','failure_type':'actual_stage_unconfirmed','motion_attempted':False,
            'next_step':'Use existing actual/retained-reference reconciliation before any new basic action; a new trial identity is not physical recovery.'}
    if (stage.get('receipt',{}).get('driver_pid')==before['driver_pid'] and
            stage.get('phase') in ('closed','lifted')):
        contact_pending=True
    stage_receipt=stage.get('receipt') or {}
    finished=max((previous or {}).get('completed_unix_ns',0),
        stage_receipt.get('completed_unix_ns',0) if stage_receipt.get('driver_pid')==before['driver_pid'] else 0)
    if previous or finished:
        if (not finished or not snapshot or not snapshot.get('frames') or any(
                f.get('source')!='robot_bridge' or
                f.get('components',{}).get('image',{}).get('received_unix_ns',0)<=finished
                for f in snapshot['frames'].values())):
            return {'status':'needs_agent_decision','failure_type':'observation_predates_physical_operation',
                    'motion_attempted':False,'next_step':'Assess a new post-operation observation; historical snapshots remain readable but cannot override this receipt.'}
    if previous:
        relevant=stage_receipt.get('completed_unix_ns',0)<=previous['started_unix_ns']
        if previous.get('release_pending') or (recorded or {}).get('release_pending'):
            return {'status':'needs_agent_decision','failure_type':'release_scene_reconciliation_required',
                'motion_attempted':False,'next_step':'Reobserve the released object and reconcile the existing scene; attachment was not silently deleted.'}
        if relevant and previous.get('status') not in ('succeeded','reconciled_no_target_motion','reconciled_partial_motion'):
            return {'status':'stopped','failure_type':'previous_basic_motion_unknown_no_replay','motion_attempted':False}
    context={'request':{'request_id':directory.name,'parameters':{
        'grasp_ready':assessment.get('ready_to_close'),'concrete_blockers':assessment.get('concrete_blockers')}},
        'results':[],'state':{'robot':before}}
    state={'robot':before};revision='general:'+directory.name
    if request['action']=='move_relative':
        if (contact_pending or holding in ('candidate','holding')) and not attached:
            return {'status':'needs_agent_decision','failure_type':'carried_geometry_missing','motion_attempted':False}
        # Use the SAME selected actual sample as the existing planner, not a
        # CAN FK from a different receive instant paired with a ROS start.
        _,reference_q,_=port._q(state)
        reference_tcp=port.model.forward(reference_q)
        goal=relative_goal(reference_tcp,request['translation_m'],request['rotation_vector_rad'],request['frame'])
        prepared=port._prepare_pose(state,goal.tolist(),revision)
        if prepared.get('status')!='succeeded':return {**prepared,'motion_attempted':False}
        bundle=prepared['bundle'];bundle['adaptive_timing']=True
        # Original measured-start/retained-command match plus dense scene check.
        current=reader();state={'robot':current}
        if current['driver_pid']!=before['driver_pid']:raise ValueError('current_driver_changed')
        if not port.motion_start_matches(bundle,state):
            refreshed=port.refresh_motion_start(bundle,state)
            if refreshed.get('status')!='succeeded':return {**refreshed,'motion_attempted':False}
            bundle={**refreshed['bundle'],'adaptive_timing':True}
        checked=port.revalidate_motion(bundle,state)
        if checked.get('status')!='succeeded':return {**checked,'motion_attempted':False}
        (directory/'goal.json').write_text(json.dumps({'actual_reference_tcp':reference_tcp.tolist(),
            'reference_q':reference_q.tolist(),'reference_source':'same full ROS joint sample selected by MoveItPlanningPort._q',
            'goal_tcp':goal.tolist(),'relative_intent':request,'current_robot':current,'scene':scene},indent=2))
        mark(current,scene)
        response=actuators.transport(bundle,context)
    else:
        command=request['gripper_command']
        target=.012 if command=='close' else .044
        checked=port.check_gripper_sweep(state,target)
        if checked.get('status')!='succeeded':return {**checked,'motion_attempted':False}
        if command=='close' and (assessment.get('ready_to_close') is not True or assessment.get('concrete_blockers')!=[]):
            return {'status':'needs_agent_decision','failure_type':'original_closing_admission_required','motion_attempted':False}
        mark(before,scene)
        if command=='close':
            response=actuators.close({},context)
            # The legacy actuator's convenience verdict is not object truth;
            # expose the original measured closure outcome below instead.
            response={k:v for k,v in response.items() if k!='verdict'}
        else:response=actuators.release({'release':{'target_position':target,'duration':3.,'steps':20}},context)
        goal=None
    after=reader();final_scene=backend.read()
    evidence=response.get('evidence') or {}
    outcome=(evidence.get('outcome') or evidence).get('state')
    opened=response.get('status')=='succeeded' and outcome=='opening_sequence_finished'
    return {'status':response.get('status','unknown'),'action':request['action'],'motion_attempted':True,
        'failure_type':response.get('error') or evidence.get('error'),
        'motion_completed':request['action']=='move_relative' and response.get('status')=='succeeded',
        'target_slide_position_m':None if request['action']=='move_relative' else target,
        'goal_tcp':goal.tolist() if goal is not None else None,
        'relative_reference':{'tcp':reference_tcp.tolist(),'actual_q':reference_q.tolist(),
            'source':'same ROS joint sample as planner start','header':before['full_joint_state'].get('header')} if goal is not None else None,
        'actual_before':before,'actual_after':after,'actual_tcp':after['T_base_tcp'],
        'gripper_outcome':outcome,'object_grasp_confirmed':False,'task_success':False,
        'contact_candidate_pending':outcome=='contact_candidate' or (contact_pending and not opened),
        'release_pending':opening and (bool(attached) or holding!='empty' or contact_pending),
        'attached_object_ids_before':[a['object']['id'] for a in attached],
        'attached_objects_after':attached_right(final_scene),'execution_feedback':response,
        'scene_policy':'Existing attached geometry preserved; release is not visual confirmation or permission to remove objects.'}


def run(bundle_id,payload,*,execute=False):
    import re
    if not re.fullmatch(r'general_[0-9a-f]{32}',bundle_id):raise ValueError('invalid_general_bundle_identity')
    directory=BASE/bundle_id
    result={'status':'rejected','bundle_id':bundle_id,'motion_attempted':False}
    if not execute:return {**result,'failure_type':'execution_not_armed'}
    from openarm_mcp.robot_actions import schema
    from jsonschema import validate
    from openarm_mcp.task_evidence import load
    validate(payload['request'],schema())
    snapshot,_=load(payload['snapshot_reference'])
    if not snapshot['frames'] or any(f.get('source')!='robot_bridge' for f in snapshot['frames'].values()):raise ValueError('live_snapshot_required')
    directory.mkdir(parents=True,exist_ok=False)
    (directory/'request.json').write_text(json.dumps(payload,indent=2))
    sources=[Path(__file__),ROOT/'src/task_runtime/moveit_port.py',ROOT/'src/task_runtime/subprocess_adapter.py',
        ROOT/'generated/v10_bimanual_stock_gravity.urdf',ROOT/'config/moveit_pose6d_frozen.yaml']
    (directory/'source_hashes.json').write_text(json.dumps({str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in sources},indent=2))
    def mark(actual,scene):
        nonlocal result
        with (directory/'mcp_execution_claim.json').open('x') as stream:json.dump({'started_unix_ns':time.time_ns()},stream)
        result['motion_attempted']=True
        marker={'status':'unknown','bundle_id':bundle_id,'driver_pid':actual['driver_pid'],
            'started_unix_ns':time.time_ns(),'carried_geometry':attached_right(scene)}
        temp=MARKER.with_suffix('.tmp');temp.write_text(json.dumps(marker));temp.replace(MARKER)
    try:
        result.update(hardware(payload['request'],directory,mark,snapshot))
    except Exception as error:
        result.update(status='unknown' if result['motion_attempted'] else 'rejected',failure_type=str(error))
    (directory/'result.json').write_text(json.dumps(result,indent=2))
    if result['motion_attempted']:
        marker=json.loads(MARKER.read_text());retained=ROOT/'generated/j4_terminal_test/last_cartesian_state.json'
        marker.update(status=result['status'],completed_unix_ns=time.time_ns(),
            result_sha256=hashlib.sha256((directory/'result.json').read_bytes()).hexdigest(),
            retained_sha256=hashlib.sha256(retained.read_bytes()).hexdigest() if retained.exists() else None,
            release_pending=result.get('release_pending',False),gripper_outcome=result.get('gripper_outcome'))
        temp=MARKER.with_suffix('.tmp');temp.write_text(json.dumps(marker));temp.replace(MARKER)
    # Full scene, CAN/ROS and actuator result stay in the bundle, not default text.
    joints=(result.get('actual_after') or {}).get('full_joint_state',{})
    names=joints.get('name',[]);positions=joints.get('position',[])
    finger=[i for i,n in enumerate(names) if n.startswith('openarm_right_finger_joint')]
    measured={'source':'current ROS full_joint_state','header':joints.get('header'),
        'joint_names':[names[i] for i in finger],'slide_positions_m':[positions[i] for i in finger],
        'inner_jaw_opening_m':None,'interpretation':'Measured slide, not jaw gap, force or object holding.'}
    feedback=result.get('execution_feedback') or {}
    evidence=feedback.get('evidence') or {}
    measured['action_finger_final_m']=evidence.get('finger_final_m')
    return {k:result[k] for k in ('status','bundle_id','action','motion_attempted','motion_completed','failure_type','error',
        'goal_tcp','relative_reference','gripper_outcome','contact_candidate_pending','object_grasp_confirmed','task_success','release_pending') if k in result} | {
        'actual_tcp':result.get('actual_tcp'),'gripper_feedback':measured,'target_slide_position_m':result.get('target_slide_position_m'),
        'actual_tcp_source':'encoder FK from current passive CAN feedback, not external metrology',
        'failure_evidence':{'contacts':(result.get('evidence') or {}).get('contacts'),
                            'checked_samples':result.get('checked')},
        'execution_summary':{k:evidence[k] for k in ('stages','active_stage','error','guard_fault','arrival',
            'controller_failure','partial_motion_possible','completed_execution_stages') if k in evidence},
        'attached_object_ids':[a['object']['id'] for a in result.get('attached_objects_after',[])],
        'artifacts':str(directory),'validation_status':'supervised_E2_004_005_examples_workspace_wide_reliability_unverified',
        'state_interpretation':{'execution_status':result.get('status'),
            'gripper_outcome':result.get('gripper_outcome'),
            'meaning':'contact_or_empty_close_unconfirmed does not establish object contact/holding or unknown arm motion. Reassess holding from current dual images, feedback and scene; contact_candidate, attachments, release_pending and actual unknown execution remain binding.'}}


def hardware(request,directory,mark,snapshot):
    """Real existing ROS/MoveIt/guarded composition, never used by offline tests."""
    import rclpy
    from controllers.serial_chain_kinematics import SerialChainKinematics
    from task_runtime.runtime_reader import PassiveRuntimeReader
    from task_runtime.moveit_port import MoveItPlanningPort
    from task_runtime.subprocess_adapter import ExistingCommand,ExistingActuators
    from scene.ros_backend import MoveItSceneBackend
    from scene.manager import SceneManager
    rclpy.init();node=rclpy.create_node('rua_right_basic_action');reader=None
    try:
        model=SerialChainKinematics.from_urdf_file(ROOT/'generated/v10_bimanual_stock_gravity.urdf','right')
        reader=PassiveRuntimeReader(node,model,ROOT/'generated/stage3_gripper_measured_start_v2_20261130/staging/manifest.json',root=ROOT,bus='can0',read_timeout_s=4.)
        backend=MoveItSceneBackend(node,timeout_sec=4.)
        protected=json.loads((ROOT/'config/scene/measured_20261130.json').read_text())['protected']
        SceneManager(backend,directory/'scene_state.json',protected)._check_protected(backend.read())
        settings=dict(motion_seconds=8,opening_target_m=.044,opening_samples=33,joint_goal_tolerance_rad=.00001,
            allowed_planning_time_s=10.,planning_attempts=10,velocity_scaling=.15,acceleration_scaling=.1,
            collision_sample_spacing_rad=.01,service_timeout_s=4.,planning_timeout_s=25.,opening_duration_s=3.,opening_steps=20)
        port=MoveItPlanningPort(node,model,directory/'planning',settings)
        actuators=ExistingActuators(ExistingCommand(ROOT,directory/'execution'),reader,correction=None)
        return perform(request,reader=reader,port=port,actuators=actuators,backend=backend,directory=directory,mark=mark,snapshot=snapshot)
    finally:
        if reader:reader.close()
        node.destroy_node();rclpy.shutdown()
