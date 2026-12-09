"""Wire the existing prepared opening operation; no new motor policy.

Only the fixed execution worker imports this module. The MCP caller cannot
provide settings, paths, code or a gripper target.
"""
import json
import hashlib
from pathlib import Path


def retained_handoff_required(current):
    """Same controller cases as ORIGINAL ExistingActuators._forward_to_jtc.

    A freshly planned bundle from an already active retained JTC must not ask
    the forward-only handoff script to repeat the controller switch.
    """
    controllers=current['controllers']
    if (controllers.get('right_joint_trajectory_controller')=='active'
        and controllers.get('right_forward_position_controller')=='inactive'):
        return False
    if (controllers.get('right_joint_trajectory_controller')=='inactive'
        and controllers.get('right_forward_position_controller')=='active'):
        return True
    raise ValueError('existing_retained_handoff_startup_not_ready')


def bind(directory, prepared_bundle, candidate, planning_settings):
    """Program-side registration after original preparation succeeds; no I/O to robot."""
    directory = Path(directory)
    manifest = json.loads((directory/'bundle.json').read_text())
    if (directory/'mcp_execution_claim.json').exists():
        raise ValueError('execution_bundle_already_claimed')
    if not prepared_bundle['requires_open']:
        return False
    if prepared_bundle['source_revision'] != manifest['revision']:
        raise ValueError('opening_preparation_revision_mismatch')
    opening = prepared_bundle['open']
    if opening != {'target_position': planning_settings['opening_target_m'],
                   'duration': planning_settings['opening_duration_s'],
                   'steps': planning_settings['opening_steps']}:
        raise ValueError('original_preparation_settings_mismatch')
    # Bind the same planned pose and artifacts, not merely a successful marker.
    for key in ('plan', 'goal'):
        if Path(prepared_bundle['pregrasp'][key]).read_bytes() != (directory/(key+'.json')).read_bytes():
            raise ValueError('opening_preparation_artifact_mismatch')
    goals = json.loads((directory/'goal.json').read_text())['key_tcp_poses']
    if goals[manifest.get('goal_key', 'pregrasp')] != candidate['key_tcp_poses']['pregrasp']:
        raise ValueError('opening_preparation_goal_mismatch')
    data = {'source': 'original_prepare_grasp_candidate', 'replay': False,
            'driver_pid': manifest['driver_pid'], 'revision': manifest['revision'],
            'candidate': candidate, 'candidate_index': prepared_bundle['candidate_id'],
            'planning_settings': planning_settings}
    path = directory/'opening_preparation.json'
    with path.open('x') as stream:
        json.dump(data, stream, indent=2)
    manifest['opening_preparation'] = True
    manifest['sha256']['opening_preparation'] = hashlib.sha256(path.read_bytes()).hexdigest()
    temporary = directory/'bundle.opening.tmp'
    temporary.write_text(json.dumps(manifest, indent=2))
    temporary.replace(directory/'bundle.json')
    return True


def opening_stage(spec, *, port, runtime_reader, backend, context):
    """Original preparation -> original opening -> measured path revalidation."""
    from copy import deepcopy
    before = runtime_reader()
    if before['driver_pid'] != spec['driver_pid']:
        return {'status': 'failed', 'error': 'current_driver_identity_mismatch'}
    state = {'robot': before, 'observation': {'revision': spec['revision']}}
    sweep = port.check_opening_sweep(state)
    if sweep.get('status') != 'succeeded':
        return {'status':'failed','error':'opening_sweep_failed','validation':sweep}
    settings=spec['planning_settings']
    bundle={'requires_open':True,'open':{'target_position':settings['opening_target_m'],
        'duration':settings['opening_duration_s'],'steps':settings['opening_steps']},
        'pregrasp':deepcopy(context['admitted_pregrasp']),
        'final_approach':{'goal':spec['candidate']['key_tcp_poses']['grasp']},
        'source_revision':spec['revision'],'candidate_id':spec['candidate_index']}
    checked = port.validate_grasp(bundle, state)
    if checked.get('status') != 'succeeded':
        return {'status': 'failed', 'error': 'original_prepared_bundle_invalid',
                'validation': checked}
    context['state'] = {**state, 'artifacts': {'grasp_bundle': bundle}}
    opened = backend.open_prepared(context)
    if opened.get('status') != 'succeeded':
        return {'status': opened.get('status', 'unknown'),
                'error': 'original_opening_unconfirmed', 'opening': opened}
    # Original actuator normally returns fresh robot feedback. Always read again:
    # no planned opening is substituted for a measured finger position.
    after = runtime_reader()
    if after['driver_pid'] != spec['driver_pid']:
        return {'status': 'unknown', 'error': 'current_driver_identity_mismatch',
                'opening': opened}
    after_state={'robot':after}
    validated=(port.revalidate_motion(bundle['pregrasp'],after_state)
               if port.motion_start_matches(bundle['pregrasp'],after_state)
               else {'status':'failed','error':'post_opening_start_changed'})
    if validated.get('status')!='succeeded':
        refreshed=port.refresh_motion_start(bundle['pregrasp'],after_state)
        if refreshed.get('status')!='succeeded':
            return {'status':'failed','error':'post_opening_motion_preparation_failed',
                    'opening':opened,'preparation':refreshed,'arm_trajectory_sent_by_opening_stage':False}
        validated={'status':'succeeded','post_opening_plan':refreshed['bundle'],
                   'replaced_path_reason':validated.get('error')}
    return {'status': 'succeeded' if validated.get('status') == 'succeeded' else 'failed',
            'opening': opened, 'robot_before': before, 'robot_after': after,
            'actual_opening_path_validation': validated,
            'arm_trajectory_sent_by_opening_stage': False}


def run(spec, directory, paths, manifest):
    """ROS composition using unmodified existing implementations."""
    import rclpy
    from controllers.serial_chain_kinematics import SerialChainKinematics
    from task_runtime.moveit_port import MoveItPlanningPort
    from task_runtime.runtime_reader import PassiveRuntimeReader
    from task_runtime.subprocess_adapter import ExistingCommand, ExistingActuators
    from task_runtime.openarm_backend import OpenArmBackend
    root = Path(__file__).resolve().parents[3]
    rclpy.init()
    node = rclpy.create_node('codex_original_opening_preparation')
    reader = None
    try:
        model = SerialChainKinematics.from_urdf_file(root/'generated/v10_bimanual_stock_gravity.urdf', 'right')
        reader = PassiveRuntimeReader(node, model,
            root/'generated/stage3_gripper_measured_start_v2_20261130/staging/manifest.json',
            root=root, bus='can0', read_timeout_s=4.)
        port = MoveItPlanningPort(node, model, directory/'opening_revalidation_plans', spec['planning_settings'])
        commands = ExistingCommand(root, directory/'opening_execution')
        actuators = ExistingActuators(commands, reader, correction=None)
        backend = OpenArmBackend(planner=port, actuators=actuators, verifier=None, scenes=None)
        review = json.loads(paths['review'].read_text())
        context = {'request': {'request_id': review['request_id']}, 'results': [],
                   'admitted_pregrasp': {**{k: str(v) for k, v in paths.items()},
                       'goal_key': manifest.get('goal_key', 'pregrasp')}}
        result = opening_stage(spec, port=port, runtime_reader=reader, backend=backend, context=context)
        refreshed=result.get('actual_opening_path_validation',{}).get('post_opening_plan')
        if result.get('status')=='succeeded' and refreshed:
            import shutil
            # Keep the original bundle and review as evidence, replace only the
            # unexecuted arm plan with a fully checked same-goal post-open plan.
            archive=directory/'pre_opening_plan';archive.mkdir()
            updated=json.loads(paths['review'].read_text())
            for key in ('plan','review'):
                shutil.copy2(paths[key],archive/(key+'.json'))
            shutil.copy2(refreshed['plan'],paths['plan'])
            updated['plan_sha256']=hashlib.sha256(paths['plan'].read_bytes()).hexdigest()
            paths['review'].write_text(json.dumps(updated,indent=2))
            bundle_path=paths['plan'].parent/'bundle.json'
            current_manifest=json.loads(bundle_path.read_text())
            for key in ('plan','review'):
                current_manifest['sha256'][key]=hashlib.sha256(paths[key].read_bytes()).hexdigest()
            bundle_path.write_text(json.dumps(current_manifest,indent=2))
        (directory/'opening_result.json').write_text(json.dumps(result, indent=2))
        return result
    finally:
        if reader is not None:
            reader.close()
        node.destroy_node()
        rclpy.shutdown()
