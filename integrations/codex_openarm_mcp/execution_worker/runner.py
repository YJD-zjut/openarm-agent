"""Fixed bridge to ORIGINAL guarded approach executor; no model command strings."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time

ROOT=Path(__file__).resolve().parents[3]
BASE=ROOT/'integrations/codex_openarm_mcp/runtime/skills'
sys.path[:0]=[str(ROOT/'src'),str(ROOT/'scripts'),str(ROOT/'external/openarm_agent'),str(ROOT/'integrations/codex_openarm_mcp/src'),str(ROOT/'integrations/codex_openarm_mcp/execution_worker')]
from openarm_agent.action_evidence import supports


def load_bundle(bundle_id,skill):
    if type(bundle_id) is not str or not re.fullmatch(r'[a-zA-Z0-9_-]{1,80}',bundle_id):
        raise ValueError('invalid_bundle_id')
    directory=(BASE/bundle_id).resolve()
    if not directory.is_relative_to(BASE.resolve()):raise ValueError('bundle_path_denied')
    manifest=json.loads((directory/'bundle.json').read_text())
    if skill not in ('approach','move_to_observation_pose','retreat_for_observation') or manifest.get('skill')!=skill:raise ValueError('skill_not_connected')
    if manifest.get('source')!='current_robot_planning' or manifest.get('replay') is not False:
        raise ValueError('live_execution_bundle_required')
    initialization = (skill == 'move_to_observation_pose' and manifest.get('phase') == 'global'
        and manifest.get('evidence') == {'operator_requested_observation_initialization': True})
    operator_return=(skill=='move_to_observation_pose'
        and manifest.get('evidence')=={'operator_requested_observation_return':True})
    if operator_return:
        from observation_pose import require_operator_return_stage
        from openarm_mcp.stage_evidence import StageEvidence
        stage=StageEvidence().current()
        require_operator_return_stage(stage,manifest.get('return_stage_token'))
        if stage['phase']!=manifest['phase']:raise ValueError('observation_return_stage_changed')
    if not initialization and not operator_return and not supports(skill,manifest['evidence']):
        raise ValueError('action_evidence_missing')
    if skill == 'move_to_observation_pose' and not initialization and not operator_return:
        from openarm_mcp.stage_evidence import StageEvidence
        from openarm_mcp.recovery import observation_reference
        current = StageEvidence().current()
        if (not observation_reference(current) or current['phase'] != manifest.get('phase')
                or current.get('stage_token') != manifest.get('return_stage_token')):
            raise ValueError('observation_reference_changed')
    paths={}
    for field in ('plan','goal','review'):
        path=directory/(field+'.json')
        if path.is_symlink():raise ValueError('bundle_symlink_denied')
        if hashlib.sha256(path.read_bytes()).hexdigest()!=manifest['sha256'][field]:
            raise ValueError('bundle_hash_mismatch')
        paths[field]=path
    if type(manifest.get('driver_pid')) is not int or manifest['driver_pid']<=0:
        raise ValueError('current_driver_identity_required')
    review=json.loads(paths['review'].read_text())
    if review.get('target_revision')!=manifest.get('revision') or not manifest.get('revision'):
        raise ValueError('bundle_revision_mismatch')
    return directory,manifest,paths


def load_opening_preparation(directory,manifest,paths):
    """Optional program artifact, not an MCP argument or a new skill name."""
    if manifest.get('opening_preparation') is not True:
        return None
    path=directory/'opening_preparation.json'
    if path.is_symlink() or hashlib.sha256(path.read_bytes()).hexdigest()!=manifest['sha256'].get('opening_preparation'):
        raise ValueError('opening_preparation_hash_mismatch')
    spec=json.loads(path.read_text())
    if (spec.get('driver_pid')!=manifest['driver_pid'] or spec.get('revision')!=manifest['revision']
        or spec.get('source')!='original_prepare_grasp_candidate' or spec.get('replay') is not False):
        raise ValueError('opening_preparation_identity_mismatch')
    goal=json.loads(paths['goal'].read_text())['key_tcp_poses'][manifest.get('goal_key','pregrasp')]
    if spec['candidate']['key_tcp_poses']['pregrasp']!=goal:
        raise ValueError('opening_preparation_goal_mismatch')
    from continuation import require_face_aligned_candidate
    require_face_aligned_candidate(spec['candidate'])
    return spec


def apply_environment(directory,manifest):
    environment=directory/'ros_environment.json'
    if environment.exists():
        if environment.is_symlink() or hashlib.sha256(environment.read_bytes()).hexdigest()!=manifest['sha256'].get('ros_environment'):
            raise ValueError('ros_environment_hash_mismatch')
        values=json.loads(environment.read_text())
        allowed={'AMENT_PREFIX_PATH','COLCON_PREFIX_PATH','CMAKE_PREFIX_PATH','LD_LIBRARY_PATH',
                 'PYTHONPATH','ROS_DISTRO','ROS_VERSION','ROS_PYTHON_VERSION','ROS_DOMAIN_ID',
                 'ROS_LOCALHOST_ONLY','RMW_IMPLEMENTATION'}
        if set(values)-allowed or any(type(v) is not str for v in values.values()):
            raise ValueError('invalid_ros_environment')
        # The dynamic loader reads LD_LIBRARY_PATH at process startup.
        # Updating os.environ alone cannot make rclpy's shared libraries
        # available. Restart this fixed worker before claiming any bundle
        # or importing/instantiating hardware components. On the next start
        # the verified environment matches, so this happens at most once.
        restart_for_loader = os.environ.get('LD_LIBRARY_PATH') != values.get('LD_LIBRARY_PATH', os.environ.get('LD_LIBRARY_PATH'))
        os.environ.update(values)
        if restart_for_loader:
            os.execve(sys.executable, [sys.executable, str(Path(__file__).resolve()), *sys.argv[1:]], dict(os.environ))
        for path in values.get('PYTHONPATH','').split(os.pathsep):
            if path and path not in sys.path:sys.path.append(path)


def arrival_position_tolerance_mm():
    value=os.environ.get('OPENARM_APPROVED_POSITION_TOLERANCE_MM','3')
    if value not in ('3','5'):raise ValueError('unsupported_scoped_arrival_policy')
    return float(value)



def reassess_completed_arrival(directory,manifest,original,hooks,goal,tolerance):
    """One read-only check after a completed correction; never replay motion."""
    if (manifest['skill']!='approach' or original.get('error')!='actual_goal_not_reached'
        or original.get('stages',[])[-2:]!=['new_observation','arrival_check']):return None
    import hashlib
    retained=ROOT/'generated/j4_terminal_test/last_cartesian_state.json'
    reference=retained.read_bytes();state=json.loads(reference)
    if state['driver_pid']!=manifest['driver_pid']:raise ValueError('arrival_reassessment_driver_changed')
    hooks.end_ns=time.time_ns()
    observed=hooks.observe()  # Original fresh camera/joint checks, no commands.
    assessment=hooks.assess(goal,observed)
    if retained.read_bytes()!=reference:raise ValueError('arrival_reassessment_reference_changed')
    if assessment.get('arrived') is not True:return None
    original_hash=hashlib.sha256((directory/'execution/result.json').read_bytes()).hexdigest()
    policy=directory/'execution/arrival_policy.json'
    result={'success':True,'arrival':assessment,'observation_revision':observed.get('revision'),
        'position_tolerance_mm':tolerance,'orientation_tolerance_deg':1.,
        'authorization':'same_execution_scoped_policy_no_motion_recheck',
        'original_result_sha256':original_hash,'policy_sha256':hashlib.sha256(policy.read_bytes()).hexdigest(),
        'motion_commands':0}
    path=directory/'execution/arrival_reassessment.json';path.write_text(json.dumps(result,indent=2))
    receipt={'skill':'approach','source':'original_guarded_executor_arrival_reassessment',
        'bundle_id':directory.name,'driver_pid':manifest['driver_pid'],'completed_unix_ns':time.time_ns(),
        'original_result_sha256':original_hash,'result_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),
        'retained_sha256':hashlib.sha256(reference).hexdigest()}
    destination=ROOT/'integrations/codex_openarm_mcp/runtime/observation_stage.json'
    tmp=destination.with_suffix('.tmp');tmp.write_text(json.dumps(receipt,indent=2));tmp.replace(destination)
    return {'assessment':result,'receipt':receipt}


def run(bundle_id,skill,*,execute=False,command=subprocess.run):
    if skill in ('visual_align','grasp','lift'):
        from continuation import run as continuation_run
        return continuation_run(bundle_id,skill,execute=execute)
    start=time.monotonic()
    result={'skill':skill,'bundle_id':bundle_id,'status':'rejected','execution_requested':execute,
            'motion_completed':False,'object_grasp_confirmed':False,'task_success':False}
    try:
        directory,manifest,paths=load_bundle(bundle_id,skill)
        apply_environment(directory,manifest)
        if skill=='move_to_observation_pose':
            from observation_pose import validate_reference
            validate_reference(manifest,paths)
        from argparse import Namespace
        from execute_moveit_then_pose6d import validate_files
        goal_key=manifest.get('goal_key','pregrasp')
        if goal_key not in ('pregrasp','target'):raise ValueError('unsupported_goal_key')
        args=Namespace(**paths,goal_key=goal_key,check_live_corridor=True)
        goal,review=validate_files(args)
        opening_spec=load_opening_preparation(directory,manifest,paths)
        result.update(observation_revision=manifest['revision'],task=manifest.get('task'),
            evidence_provider='openarm_agent.action_evidence.supports',file_validation_pass=True,
            opening_preparation_present=opening_spec is not None)
        if not execute:
            result.update(status='validated_not_executed',hardware_calls=0)
            return result
        from openarm_mcp.stage_evidence import StageEvidence
        StageEvidence().require_resolved_release(manifest['driver_pid'])
        if skill=='retreat_for_observation':
            from observation_retreat import validate_execution
            validate_execution(directory,manifest)
        if skill=='approach':
            from observation_pose import require_local_preparation
            require_local_preparation(manifest)
        # Single admitted call. Core executor independently claims request_id and
        # checks fresh state/start, reference continuity and correction corridor.
        with (directory/'mcp_execution_claim.json').open('x') as stream:
            json.dump({'skill':skill,'started_unix_ns':time.time_ns()},stream)
        output=directory/'execution';output.mkdir(exist_ok=False)
        if opening_spec is not None:
            from execute_moveit_then_pose6d import HardwareHooks
            args.output=output;args.bridge='http://127.0.0.1:18765'
            HardwareHooks(args,goal).preflight()
            from opening_preparation import run as run_opening
            opened=run_opening(opening_spec,output,paths,manifest)
            result['opening_preparation']=opened
            if opened.get('status')!='succeeded':
                result.update(status=opened.get('status','unknown'),failure_reason='opening_preparation_not_confirmed')
                return result
            # The original preflight remains required after the preparation too.
            HardwareHooks(args,goal).preflight()
        if manifest.get('requires_retained_jtc_handoff') is True:
            from execute_moveit_then_pose6d import HardwareHooks
            args.output=output;args.bridge='http://127.0.0.1:18765'
            # Original actual-start/goal/freshness checks run before controller
            # handoff, then original executor repeats them before trajectory.
            HardwareHooks(args,goal).preflight()
            with (output/'forward_to_jtc.log').open('x') as log:
                switched=command([sys.executable,str(ROOT/'scripts/handoff_retained_forward_to_jtc.py'),
                    '--output',str(output/'forward_to_jtc'),'--execute'],cwd=ROOT,
                    stdout=log,stderr=subprocess.STDOUT,check=False)
            handoff=output/'forward_to_jtc/result.json'
            if switched.returncode!=0 or not handoff.exists() or json.loads(handoff.read_text()).get('success') is not True:
                raise ValueError('existing_retained_controller_handoff_failed')
        tolerance=arrival_position_tolerance_mm()
        (output/'arrival_policy.json').write_text(json.dumps({'position_tolerance_mm':tolerance,'orientation_tolerance_deg':1.}))
        argv=[sys.executable,str(ROOT/'scripts/execute_moveit_then_pose6d.py')]
        if skill=='approach':argv.append('--adaptive-timing')
        for field,path in paths.items():argv+=['--'+field,str(path)]
        argv+=['--goal-key',goal_key,'--output',str(output),
               '--driver-pid',str(manifest['driver_pid']),'--position-tolerance-mm',str(tolerance),'--execute']
        # No timeout that abandons a possible active controller. Original bounded
        # executors own stop handling. Child writes logs, never MCP stdout.
        with (output/'executor.log').open('x') as log:
            completed=command(argv,cwd=ROOT,stdout=log,stderr=subprocess.STDOUT,check=False)
        path=output/'result.json'
        actual=json.loads(path.read_text()) if path.exists() else None
        result.update(status='succeeded' if completed.returncode==0 and actual and actual.get('success') is True else 'unknown',
            exit_code=completed.returncode,execution_feedback=actual,
            motion_completed=bool(completed.returncode==0 and actual and actual.get('success') is True),
            artifacts={'execution_directory':str(output)},failure_reason=None if actual and actual.get('success') else (actual or {}).get('error','executor_result_missing'))
        if actual and actual.get('success') is False:
            result['status']='aborted'
            from execution_feedback import register_interruption
            result['motion_evidence']=register_interruption(directory,manifest,result)
        if actual and actual.get('error')=='actual_goal_not_reached' and skill=='approach':
            from execute_moveit_then_pose6d import HardwareHooks
            from controllers.serial_chain_kinematics import SerialChainKinematics
            args.output=output;args.bridge='http://127.0.0.1:18765'
            args.position_tolerance_mm=tolerance;args.orientation_tolerance_deg=1.
            hooks=HardwareHooks(args,goal)
            hooks.model=SerialChainKinematics.from_urdf_file(ROOT/'generated/v10_bimanual_stock_gravity.urdf','right')
            reassessed=reassess_completed_arrival(directory,manifest,actual,hooks,goal,tolerance)
            if reassessed:
                result.update(status='succeeded',motion_completed=True,failure_reason=None,arrival_reassessment=reassessed)
                result['observation_stage_receipt']=reassessed['receipt']
        if result['motion_completed'] and 'arrival_reassessment' not in result:
            from observation_pose import write_receipt
            result['observation_stage_receipt']=write_receipt(directory,manifest,actual)
    except Exception as error:
        result['failure_reason']=str(error) if isinstance(error,(ValueError,FileExistsError,RuntimeError)) else type(error).__name__
        if result.get('execution_requested') and 'directory' in locals() and (directory/'mcp_execution_claim.json').exists():
            result['status']='unknown'
    finally:
        result['elapsed_seconds']=time.monotonic()-start
    return result


def preparation_environment():
    """Fixed ROS setup only; never start drivers or consume stdin before reexec."""
    if os.environ.get('OPENARM_PREPARATION_ROS_READY')=='1':return
    setup="source /opt/ros/humble/setup.bash && source /home/yjd/openarm_ws/install/setup.bash && export PYTHONPATH=/home/yjd/openarm_ws/.pydeps:${PYTHONPATH:-} && export OPENARM_PREPARATION_ROS_READY=1 && exec /usr/bin/python3 \"$@\""
    os.execv('/bin/bash',['/bin/bash','-c',setup,'openarm-fixed-ros-setup',str(Path(__file__).resolve()),*sys.argv[1:]])


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--skill',choices=['approach','move_to_observation_pose','visual_align','grasp','lift','retreat_for_observation','robot_action'],required=True)
    parser.add_argument('--bundle-id',required=True);parser.add_argument('--execute',action='store_true');parser.add_argument('--prepare',action='store_true')
    args=parser.parse_args()
    if args.skill=='robot_action':
        if args.prepare:raise ValueError('basic_action_uses_current_state_atomic_prepare_execute')
        if args.execute:preparation_environment()
        from basic_actions import run as run_basic
        from contextlib import redirect_stdout
        payload=json.loads(sys.stdin.read(2*1024*1024+1))
        with redirect_stdout(sys.stderr):result=run_basic(args.bundle_id,payload,execute=args.execute)
        print(json.dumps(result,allow_nan=False));return
    if args.prepare:
        if args.execute:raise ValueError('preparation_cannot_execute')
        from continuation import prepare_live,read
        try:
            if not re.fullmatch(r'[a-zA-Z0-9_-]{1,80}',args.bundle_id):raise ValueError('invalid_parent_id')
            parent=(BASE/args.bundle_id).resolve()
            if not parent.is_relative_to(BASE.resolve()):raise ValueError('invalid_parent_path')
            if ((args.bundle_id=='startup' and args.skill=='move_to_observation_pose')
                or (args.skill in ('approach','move_to_observation_pose') and re.fullmatch(r'general_[0-9a-f]{32}',args.bundle_id))):
                preparation_environment()
            else:
                apply_environment(parent,read(parent/'bundle.json'))
            payload=json.loads(sys.stdin.read(2*1024*1024+1))
            if payload.get('parent_bundle_id')!=args.bundle_id or payload.get('skill')!=args.skill:raise ValueError('preparation_argument_mismatch')
            from contextlib import redirect_stdout
            with redirect_stdout(sys.stderr):
                if args.skill=='retreat_for_observation':
                    if payload.get('allow_scene_update') is not True:raise ValueError('armed_recovery_preparation_required')
                    from observation_retreat import prepare
                    result=prepare(payload)
                elif args.skill in ('move_to_observation_pose','approach'):
                    from task_preparation import prepare
                    result=prepare(payload)
                else:
                    snapshot_reference=payload.pop('snapshot_reference',None)
                    prepared=prepare_live(payload)
                    if prepared.get('status')=='rejected':
                        result=prepared
                    else:
                        if snapshot_reference is not None:
                            from openarm_mcp.task_evidence import bind
                            parent_manifest=read(parent/'bundle.json')
                            preview=parent_manifest.get('task_geometry',{}).get('preview')
                            bind(BASE/prepared['bundle_id'],snapshot_reference,preview)
                        result={'status':'prepared','result':prepared,'hardware_commands':0}
        except Exception as error:result={'status':'rejected','failure_reason':str(error),'hardware_commands':0}
    else:result=run(args.bundle_id,args.skill,execute=args.execute)
    print(json.dumps(result,allow_nan=False))

if __name__=='__main__':main()
