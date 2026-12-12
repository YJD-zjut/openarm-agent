#!/usr/bin/env python3
"""Reconcile measured retained state after two explicitly evidenced handoff failures.

Default: pre-trajectory log collision. --post-moveit: completed MoveIt followed
by collision-service timeout before six-dimensional motion, not no-motion recovery.

No motion, control switch, target command, release or result rewriting. Original
unknown result/lock retained as evidence; lock is archived only after all checks.
"""
import argparse,hashlib,json,sys,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'src'),str(ROOT/'integrations/codex_openarm_mcp/src')]
RUNTIME=ROOT/'integrations/codex_openarm_mcp/runtime'
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def read(p):return json.loads(p.read_text())
def inspect_failure(directory,result):
    if result.get('status')!='unknown' or not result.get('motion_attempted'):raise ValueError('not_expected_unknown_action')
    if not str(result.get('failure_type','')).startswith('[Errno 17] File exists:'):raise ValueError('not_log_collision')
    execution=directory/'execution'
    expected=execution/(directory.name+'-0.log')
    if str(expected) not in result['failure_type']:raise ValueError('unexpected_collision_file')
    if any(execution.glob('*-pose-*')):raise ValueError('pose_execution_artifacts_present_no_reconciliation')
    handoff=execution/(directory.name+'-handoff-0')/'result.json'
    record=read(handoff)
    if record.get('success') is not True or record.get('trajectory_started') is not False or record.get('gripper_commands')!=0:
        raise ValueError('handoff_not_confirmed_no_trajectory')
    return handoff,record

def inspect_post_moveit_failure(directory,result):
    """Partial target motion requires its own genuine MoveIt/handoff evidence."""
    if result.get('status')!='unknown' or not result.get('motion_attempted'):
        raise ValueError('not_expected_unknown_action')
    path=directory/'execution'/(directory.name+'-pose-0')/'result.json'
    record=read(path)
    handoff=record.get('retained_reference_handoff',{})
    if (record.get('error')!='correction_collision_check_timeout'
        or record.get('active_stage')!='prepare_pose6d'
        or record.get('moveit_execution',{}).get('success') is not True
        or record.get('moveit_execution',{}).get('arm_goal_submitted') is not True
        or not record.get('post_moveit_feedback',{}).get('joint_state')
        or handoff.get('switch_ok') is not True
        or handoff.get('published_target_constant') is not True
        or handoff.get('cartesian_correction_started') is not False
        or record.get('gripper_commands')!=0
        or (path.parent/'motion.csv').exists()):
        raise ValueError('post_moveit_failure_not_confirmed')
    # This acknowledges completed global motion, never completion of the action
    # or success of the interrupted collision review.
    return path,{**handoff,'retained_wire_rad':handoff['retained_reference_rad']}

def hold_record(actual, wire):
    import numpy as np
    vectors = [np.asarray(v, dtype=float) for v in (actual, wire)]
    if any(v.shape != (7,) or not np.isfinite(v).all() for v in vectors):
        raise ValueError('invalid_hold_record')
    return dict(actual_rad=vectors[0].tolist(), wire_rad=vectors[1].tolist())


def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--apply',action='store_true');ap.add_argument('--post-moveit',action='store_true');args=ap.parse_args()
    from openarm_mcp.stage_evidence import GENERAL,RETAINED,BASE,StageEvidence
    marker,record=StageEvidence().general_record();directory=BASE/marker['bundle_id'];result=directory/'result.json'
    handoff,h=(inspect_post_moveit_failure if args.post_moveit else inspect_failure)(directory,record)
    reconciled_status='reconciled_partial_motion' if args.post_moveit else 'reconciled_no_target_motion'
    lock=RUNTIME/'attempts/active.json';identity=read(lock)['attempt_id'];job=RUNTIME/'attempts'/(identity+'.json');jobdata=read(job)
    body=jobdata.get('result',{}).get('structured_content') or {}
    if jobdata.get('status')!='finished' or body.get('bundle_id')!=directory.name or body.get('status')!='unknown':raise ValueError('operation_not_finished_with_same_unknown_result')
    # Existing receipt, controller source and result identities remain immutable.
    retained=read(RETAINED)
    if retained['driver_pid']!=marker['driver_pid'] or digest(RETAINED)!=marker['retained_sha256']:raise ValueError('retained_reference_changed')
    import numpy as np,rclpy
    from controllers.serial_chain_kinematics import SerialChainKinematics
    from task_runtime.runtime_reader import PassiveRuntimeReader
    from task_runtime.moveit_port import MoveItPlanningPort
    from scene.ros_backend import MoveItSceneBackend
    from scene.manager import SceneManager
    from position_code_math import intended_position_code as position_code
    out=directory/('handoff_reconciliation' if args.apply else f'handoff_review_{time.time_ns()}')
    out.mkdir(exist_ok=args.apply)
    rclpy.init();node=rclpy.create_node('reconcile_known_basic_handoff');reader=None
    try:
        model=SerialChainKinematics.from_urdf_file(ROOT/'generated/v10_bimanual_stock_gravity.urdf','right')
        reader=PassiveRuntimeReader(node,model,ROOT/'generated/stage3_gripper_measured_start_v2_20261130/staging/manifest.json',root=ROOT,bus='can0',read_timeout_s=4.)
        actual=reader();(out/'actual.json').write_text(json.dumps(actual,indent=2))
        if actual['driver_pid']!=marker['driver_pid']:raise ValueError('driver_changed')
        expected={'right_joint_trajectory_controller':'inactive','right_forward_position_controller':'active'} if args.post_moveit else {'right_joint_trajectory_controller':'active','right_forward_position_controller':'inactive'}
        if any(actual['controllers'].get(k)!=v for k,v in expected.items()):raise ValueError('controller_ownership_not_expected_retained_controller')
        if actual['library_sha256']!=actual['expected_library_sha256']:raise ValueError('hardware_library_changed')
        now=time.time_ns()
        for j in range(1,8):
            fb=actual['motor_feedback'][str(j)];wire=actual['wire_feedback'][str(j)]
            if not 0<=now-fb['received_ns']<100_000_000 or not 0<=now-wire['received_ns']<100_000_000:raise ValueError('feedback_not_current')
            if fb.get('state')!=1:raise ValueError('motor_fault')
            if position_code(wire['q'])!=position_code(h['retained_wire_rad'][j-1]):raise ValueError('wire_not_same_retained_handoff')
        if args.post_moveit:
            # Existing capture verifies unchanged wire codes and the original
            # measured stable-hold condition. It sends no motor commands.
            sys.path.insert(0,str(ROOT/'scripts'))
            from run_right_pose6d_steps import capture
            actual_anchor,wire=capture(out/'current_hold_receiver',h['retained_wire_rad'])
            (out/'current_hold.json').write_text(json.dumps(hold_record(actual_anchor,wire)))
        if args.post_moveit:
            actual=reader();(out/'actual_after_hold.json').write_text(json.dumps(actual,indent=2))
        backend=MoveItSceneBackend(node,timeout_sec=4.);scene=backend.read(planning_context=True)
        protected=read(ROOT/'config/scene/measured_20261130.json')['protected'];SceneManager(backend,out/'scene_state.json',protected)._check_protected(scene)
        (out/'scene.json').write_text(json.dumps(scene,indent=2))
        port=MoveItPlanningPort(node,model,out/'planning',dict(motion_seconds=8,opening_target_m=.044,opening_samples=33,joint_goal_tolerance_rad=.00001,allowed_planning_time_s=10.,planning_attempts=10,velocity_scaling=.15,acceleration_scaling=.1,collision_sample_spacing_rad=.01,service_timeout_s=4.,planning_timeout_s=25.,opening_duration_s=3.,opening_steps=20))
        msg,q,_=port._q({'robot':actual});valid=port._valid(q,msg)
        (out/'current_validity.json').write_text(json.dumps(valid,indent=2))
        if not valid.get('valid'):raise ValueError('current_scene_state_invalid')
        assessment={'source':('operator_authorized_verified_post_moveit_reference_reconciliation' if args.post_moveit else 'operator_authorized_verified_pretrajectory_handoff_reconciliation'),'bundle_id':directory.name,
            'driver_pid':actual['driver_pid'],'original_result_sha256':digest(result),'handoff_sha256':digest(handoff),
            'retained_sha256':digest(RETAINED),'actual_sha256':digest(out/'actual.json'),'scene_sha256':digest(out/'scene.json'),
            'current_validity_sha256':digest(out/'current_validity.json'),'target_trajectory_started':args.post_moveit,'collision_review_completed':False if args.post_moveit else None,
            'original_action_completed':False,'state_reconciled':True,'applied_unix_ns':time.time_ns()}
        (out/'assessment.json').write_text(json.dumps(assessment,indent=2))
        if args.apply:
            update={**marker,'status':reconciled_status,'reconciliation_sha256':digest(out/'assessment.json'),
                'completed_unix_ns':assessment['applied_unix_ns']}
            # Original marker and job/result remain unmodified in archive.
            (out/'original_general_operation.json').write_bytes(GENERAL.read_bytes())
            temp=GENERAL.with_suffix('.tmp');temp.write_text(json.dumps(update));temp.replace(GENERAL)
            lock.rename(out/'original_active_lock.json')
        print(json.dumps({'status':reconciled_status if args.apply else 'review_only','artifacts':str(out),'motion_commands':0}))
    finally:
        if reader:reader.close()
        node.destroy_node();rclpy.shutdown()
if __name__=='__main__':main()
