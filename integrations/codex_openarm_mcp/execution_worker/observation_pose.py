"""A historical observed goal, freshly planned; never replay a historical path."""
import hashlib
import json
from pathlib import Path
import time
import sys

ROOT=Path(__file__).resolve().parents[3]
for _path in (ROOT/'src',ROOT/'external/openarm_agent'):
    if str(_path) not in sys.path:sys.path.insert(0,str(_path))
SEALED=ROOT/'baselines/20261130_agent_grasp_lift_v1/snapshot/project'
FRAME=SEALED/'results/agent_restart_20261130_1796009473715929446/initial_observation/d435.json'
MODEL=SEALED/'generated/v10_bimanual_stock_gravity.urdf'
POSE_ID='e08_right_observation'


def reference_goal():
    from controllers.serial_chain_kinematics import SerialChainKinematics
    registry=ROOT/'config/observation_poses/default.json'
    if registry.exists():
        selected=json.loads(registry.read_text())
        record=(ROOT/selected['record']).resolve()
        if (not record.is_relative_to((ROOT/'config/observation_poses').resolve())
            or record.is_symlink() or hashlib.sha256(record.read_bytes()).hexdigest()!=selected['sha256']):
            raise ValueError('taught_observation_record_mismatch')
        data=json.loads(record.read_text());modelpath=ROOT/data['model_path']
        if hashlib.sha256(modelpath.read_bytes()).hexdigest()!=data['model_sha256']:
            raise ValueError('taught_observation_model_mismatch')
        model=SerialChainKinematics.from_urdf_file(modelpath,'right')
        if data['joint_names']!=list(model.joint_names) or not model.within_limits(data['positions']):
            raise ValueError('taught_observation_joints_invalid')
        return model.forward(data['positions']).tolist(),{
            'kind':'operator_selected_taught_observation_encoder_FK_goal_not_trajectory',
            'pose_id':POSE_ID,'source_revision':data['source_recorded_at'],
            'source_files_sha256':{str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest()
                                   for p in (registry,record,modelpath)},
            'recorded_joint_positions':data['positions'],
            'external_accuracy_verified':False,'currently_target_visible':None}
    data=json.loads(FRAME.read_text());model=SerialChainKinematics.from_urdf_file(MODEL,'right')
    state=data['joint_state']
    if state['name']!=list(model.joint_names):raise ValueError('observation_reference_joint_order')
    return model.forward(state['position']).tolist(), {
        'kind':'sealed_real_D435_observation_encoder_FK_goal_not_trajectory',
        'pose_id':POSE_ID,'source_revision':data['revision'],
        'source_files_sha256':{str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in (FRAME,MODEL)},
        'external_accuracy_verified':False,'currently_target_visible':None}


def validate_reference(manifest,paths):
    goal,reference=reference_goal()
    supplied=json.loads(paths['goal'].read_text())['key_tcp_poses'][manifest.get('goal_key','target')]
    if manifest.get('pose_id')!=POSE_ID or manifest.get('pose_reference')!=reference or supplied!=goal:
        raise ValueError('observation_pose_reference_mismatch')
    if manifest.get('opening_preparation'):
        raise ValueError('observation_motion_must_not_open_gripper')


def require_operator_return_stage(stage, expected_token=None):
    # This explicit operator route is for empty/preclosure return only.
    # Carrying needs its own attached-object task planning; never auto-release.
    if (stage.get('phase') not in ('global','local','approached','aligned')
        or stage.get('snapshot_incompatible')):
        raise ValueError('observation_return_requires_known_preclosure_state')
    if expected_token is not None and stage.get('stage_token')!=expected_token:
        raise ValueError('observation_return_stage_changed')
    return stage


def prepare_bundle(directory,*,catalog,state,port,initialization=False,operator_return=False):
    """Program planning entry; caller supplies actual current reader and catalog.

    Uses the historical observation only as the GOAL. Original port recomputes
    the entire path from current actual/retained commands. No actuator calls.
    """
    import os
    import shutil
    from openarm_mcp.stage_evidence import StageEvidence
    directory=Path(directory).resolve()
    base=ROOT/'integrations/codex_openarm_mcp/runtime/skills'
    if not directory.is_relative_to(base.resolve()) or directory.exists():
        raise ValueError('new_program_bundle_directory_required')
    from opening_preparation import retained_handoff_required
    facts=(catalog.get('task_context') or {}).get('evidence',{})
    stage=StageEvidence().current()
    StageEvidence().require_resolved_release(state['robot']['driver_pid'])
    from openarm_mcp.recovery import observation_reference
    if operator_return:
        require_operator_return_stage(stage)
        facts={'operator_requested_observation_return':True}
    elif not observation_reference(stage) and not (initialization and stage['phase']=='general'):
        raise ValueError('current_stage_no_longer_global')
    if operator_return:
        pass
    elif initialization:
        if catalog.get('source')!='robot_bridge' or catalog.get('phase')!='global':
            raise ValueError('fresh_global_initialization_required')
        facts={'operator_requested_observation_initialization':True}
    elif (catalog.get('source')!='robot_bridge'
        or catalog.get('physical_phase',catalog.get('phase'))!=stage['phase']
        or catalog.get('stage_evidence',{}).get('stage_token')!=stage.get('stage_token')
        or not any(s.get('name')=='move_to_observation_pose' and s.get('available') is True for s in catalog.get('skills',[]))
        or not catalog.get('revisions',{}).get('d415')):
        raise ValueError('observation_evidence_missing')
    else:
        facts={'observation_reference_available':True}
    revision=catalog['revisions']['d415']
    goal,reference=reference_goal()
    planned=port._prepare_pose(state,goal,revision)
    if planned.get('status')!='succeeded':return planned
    directory.mkdir(parents=True)
    for key in ('plan','goal','review'):
        shutil.copyfile(planned['bundle'][key],directory/(key+'.json'))
    review=json.loads((directory/'review.json').read_text())
    review.update(request_id=directory.name,trajectory_and_correction_authorized=True,
                  authorization_source='operator-armed execute_skill required; original runtime correction checks retained')
    (directory/'review.json').write_text(json.dumps(review,indent=2))
    allowed={'AMENT_PREFIX_PATH','COLCON_PREFIX_PATH','CMAKE_PREFIX_PATH','LD_LIBRARY_PATH',
             'PYTHONPATH','ROS_DISTRO','ROS_VERSION','ROS_PYTHON_VERSION','ROS_DOMAIN_ID',
             'ROS_LOCALHOST_ONLY','RMW_IMPLEMENTATION'}
    (directory/'ros_environment.json').write_text(json.dumps({k:v for k,v in os.environ.items() if k in allowed},indent=2))
    manifest={'skill':'move_to_observation_pose','pose_id':POSE_ID,'pose_reference':reference,
              'source':'current_robot_planning','replay':False,'phase':'global' if initialization else stage['phase'],'evidence':facts,
              'return_stage_token':stage.get('stage_token'),
              'driver_pid':state['robot']['driver_pid'],'revision':revision,'goal_key':'target',
              'requires_retained_jtc_handoff':retained_handoff_required(state['robot']),
              'task':'move to observation pose; no gripper motion, closure, grasp or lift',
              'sha256':{k:hashlib.sha256((directory/(k+'.json')).read_bytes()).hexdigest()
                        for k in ('plan','goal','review','ros_environment')}}
    (directory/'bundle.json').write_text(json.dumps(manifest,indent=2))
    return {'status':'succeeded','bundle_id':directory.name,'skill':'move_to_observation_pose',
            'pose_reference':reference,'executed':False,'gripper_commands':0,
            'planning_evidence':planned.get('evidence')}


def require_local_preparation(manifest):
    from openarm_mcp.stage_evidence import StageEvidence
    from openarm_agent.action_evidence import supports
    stage=StageEvidence().current();context=manifest.get('preparation_context',{})
    recovery=context.get('recovery')
    if recovery:
        from openarm_mcp.recovery import require_current_recovery
        require_current_recovery(recovery,stage)
        if recovery.get('local_revision')!=context.get('revision'):raise ValueError('recovery_visual_revision_changed')
    from openarm_mcp.recovery import fresh_view
    if ((stage['phase']!='local' and not recovery and not fresh_view(stage)) or context.get('observation_stage_token')!=stage['stage_token']
        or context.get('camera_name')!='d435' or not context.get('revision')
        or not supports('prepare_grasp',context.get('evidence',{}))):
        raise ValueError('confirmed_observation_pose_and_local_preparation_required')


def write_receipt(directory,manifest,result):
    if result.get('success') is not True or result.get('arrival',{}).get('arrived') is not True:
        raise ValueError('observation_arrival_not_confirmed')
    retained=ROOT/'generated/j4_terminal_test/last_cartesian_state.json'
    if json.loads(retained.read_text())['driver_pid']!=manifest['driver_pid']:
        raise ValueError('observation_arrival_driver_mismatch')
    receipt={'skill':manifest['skill'],'source':'original_guarded_executor',
        'bundle_id':directory.name,'driver_pid':manifest['driver_pid'],'completed_unix_ns':time.time_ns(),
        'result_sha256':hashlib.sha256((directory/'execution/result.json').read_bytes()).hexdigest(),
        'retained_sha256':hashlib.sha256(retained.read_bytes()).hexdigest()}
    path=ROOT/'integrations/codex_openarm_mcp/runtime/observation_stage.json'
    tmp=path.with_suffix('.tmp');tmp.write_text(json.dumps(receipt,indent=2));tmp.replace(path)
    return receipt


def write_continuation_receipt(directory,manifest,result):
    """Persist original actuator evidence, never mark contact as grasp success."""
    if result.get('status')!='succeeded':raise ValueError('continuation_not_confirmed')
    skill=manifest['skill']
    if skill=='grasp':
        if result.get('evidence',{}).get('outcome',{}).get('state')!='contact_candidate':
            raise ValueError('closure_contact_not_confirmed')
    elif result.get('evidence',{}).get('arrival',{}).get('arrived') is not True:
        raise ValueError('continuation_arrival_not_confirmed')
    retained=ROOT/'generated/j4_terminal_test/last_cartesian_state.json'
    if json.loads(retained.read_text())['driver_pid']!=manifest['driver_pid']:raise ValueError('continuation_driver_changed')
    receipt={'skill':skill,'source':'original_guarded_executor','bundle_id':directory.name,
        'driver_pid':manifest['driver_pid'],'completed_unix_ns':time.time_ns(),
        'result_sha256':hashlib.sha256((directory/'execution/result.json').read_bytes()).hexdigest(),
        'retained_sha256':hashlib.sha256(retained.read_bytes()).hexdigest()}
    path=ROOT/'integrations/codex_openarm_mcp/runtime/observation_stage.json'
    tmp=path.with_suffix('.tmp');tmp.write_text(json.dumps(receipt,indent=2));tmp.replace(path)
    return receipt
