"""Offline 30mm review from saved logs; model services only, no actuator clients."""
import json
import argparse
import socket
import struct
import time
from pathlib import Path
import sys

import numpy as np
import rclpy
from moveit_msgs.srv import GetStateValidity
from sensor_msgs.msg import JointState
from scipy.spatial.transform import Rotation

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from alignment.probe_ik import solve_probe_ik
from calibration.homing_hardware import make_gravity_chain
from controllers.serial_chain_kinematics import SerialChainKinematics
from review_actual_relative_targets_offline import continuous_path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--fresh-20mm', action='store_true')
    parser.add_argument('--source-result', type=Path)
    parser.add_argument('--output-directory', type=Path)
    parser.add_argument('--left-state-plan', type=Path)
    args = parser.parse_args()
    assert args.fresh_20mm or not any((args.source_result, args.output_directory, args.left_state_plan))
    import PyKDL as kdl
    assert args.fresh_20mm and args.source_result and args.output_directory and args.left_state_plan
    source = args.source_result
    previous = json.loads(source.read_text())
    assert previous['completed'] and previous['fault'] is None
    rows = [r for r in previous['rows'] if r['bus'] == 'can0' and r['phase'] == 'post_publish']
    def last_position(identifier, offset):
        row = next(r for r in reversed(rows) if r['id'] == identifier)
        return int.from_bytes(bytes.fromhex(row['data'])[offset:offset+2], 'big') * 25 / 65535 - 12.5
    command = np.array([last_position(i, 0) for i in range(1, 8)])
    actual = np.array([last_position(i, 1) for i in range(17, 24)])
    baseline = []
    if args.fresh_20mm:
        latest, commands = {}, {}
        with socket.socket(socket.PF_CAN, socket.SOCK_RAW, socket.CAN_RAW) as bus:
            bus.setsockopt(socket.SOL_CAN_RAW, socket.CAN_RAW_FD_FRAMES, 1)
            bus.bind(('can0',))
            bus.settimeout(.2)
            end = time.monotonic() + 5
            while time.monotonic() < end:
                frame = bus.recv(72)
                ident, size = struct.unpack_from('=IB', frame)
                data, now = frame[8:8+size], time.monotonic()
                if size != 8: continue
                if 17 <= ident <= 23:
                    assert data[0] >> 4 == 1
                    latest[ident-17] = (now, int.from_bytes(data[1:3], 'big')*25/65535-12.5)
                elif 1 <= ident <= 7 and data[:7] != b'\xff'*7:
                    commands[ident-1] = (now, int.from_bytes(data[:2], 'big')*25/65535-12.5)
                if len(latest) == len(commands) == 7:
                    assert all(now-v[0] < .2 for v in [*latest.values(), *commands.values()])
                    baseline.append({'t': now, 'actual': [latest[i][1] for i in range(7)], 'command': [commands[i][1] for i in range(7)]})
        assert baseline[-1]['t']-baseline[0]['t'] > 4
        assert np.max(np.ptp([s['actual'] for s in baseline], axis=0)) < .003
        assert np.max(np.ptp([s['command'] for s in baseline], axis=0)) < .0004
        assert np.max(abs(np.array(baseline[-1]['command'])-command)) < .0004
        command, actual = np.array(baseline[-1]['command']), np.array(baseline[-1]['actual'])
    kin = SerialChainKinematics.from_urdf_file(ROOT / 'generated/v10_bimanual_stock_gravity.urdf', 'right')
    origin = kin.forward(command)
    actual_origin = kin.forward(actual)
    forward = json.loads((ROOT / 'logs/vmax10_actual_x20_plan_20261029/plan.json').read_text())
    points = np.array(forward['spatial_waypoints_rad'][::-1], float)
    assert np.max(abs(points[0] - command)) < .0004, 'Not at the retained forward endpoint'
    points[0] = command
    goal = kin.forward(points[-1])
    assert np.max(abs(np.diff(points, axis=0))) <= .012
    chain = make_gravity_chain(ROOT / 'generated/v10_bimanual_stock_gravity.urdf')
    solver = kdl.ChainDynParam(chain, kdl.Vector(0, 0, -9.81))
    left_data = json.loads(args.left_state_plan.read_text())
    assert time.time() - args.left_state_plan.stat().st_mtime < 120
    assert left_data['complete_fresh_disabled'] and left_data['continuous_disabled_feedback']
    assert left_data['command_frames'] == 0
    left = left_data['last_position_rad']
    assert len(left) == 7 and np.isfinite(left).all()
    node = None
    rclpy.init()
    try:
        node = rclpy.create_node('normal_horizontal_review_model_only')
        client = node.create_client(GetStateValidity, '/check_state_validity')
        assert client.wait_for_service(timeout_sec=5)
        invalid, torques, checks = [], [], 0
        for seed in (command, actual):
            for a, b in zip(points, points[1:]):
                for fraction in np.linspace(0, 1, 11):
                    q = seed + a - command + fraction * (b - a)
                    assert kin.within_limits(q, .02)
                    qa, g = kdl.JntArray(7), kdl.JntArray(7)
                    for i, value in enumerate(q): qa[i] = float(value)
                    assert solver.JntToGravity(qa, g) >= 0
                    torques.append([g[i] * .75 for i in range(7)])
                    for opening in (0., .044):
                        req = GetStateValidity.Request()
                        req.robot_state.is_diff = False
                        req.robot_state.joint_state = JointState(
                            name=[f'openarm_{side}_joint{i}' for side in ('left', 'right') for i in range(1, 8)] + ['openarm_left_finger_joint1', 'openarm_right_finger_joint1'],
                            position=list(left) + q.tolist() + [opening, opening])
                        future = client.call_async(req)
                        rclpy.spin_until_future_complete(node, future, timeout_sec=5)
                        assert future.done() and future.result() is not None
                        checks += 1
                        if not future.result().valid:
                            invalid.append({'segment': int(np.argmin(np.linalg.norm(points-a, axis=1))), 'fraction': float(fraction), 'opening': opening})
        endpoint = kin.forward(points[-1])
        peak = np.max(np.abs(np.asarray(torques)), axis=0)
        model_samples = np.array([kin.forward(q)[:3, 3] for q in points])
        report = {
            'execution_allowed': False, 'source': str(source),
            'source_is_saved_state_not_fresh_preflight': not args.fresh_20mm,
            'historically_executed_horizontal_path': False,
            'historical_basis': 'Stage3 ready/observation workspace evidence only; not proof of this straight path',
            'frame': 'openarm_body_link0', 'semantics': 'Reverse saved forward reference waypoints; first point uses retained encoded command; no support reset or new relative IK',
            'command_start_rad': command.tolist(), 'actual_start_rad': actual.tolist(),
            'left_actual_rad': list(left), 'left_state_source': str(args.left_state_plan),
            'waypoints_rad': points.tolist(), 'command_delta_mm': ((endpoint[:3, 3]-origin[:3, 3])*1000).tolist(),
            'goal_relative_to_actual_mm': ((endpoint[:3, 3]-actual_origin[:3, 3])*1000).tolist(),
            'goal_orientation_error_to_actual_deg': float(np.degrees(Rotation.from_matrix(actual_origin[:3, :3].T@endpoint[:3, :3]).magnitude())),
            'forward_plan': 'logs/vmax10_actual_x20_plan_20261029/plan.json',
            'expected_return_actual_rad': forward['actual_start_rad'],
            'command_orientation_error_deg': float(np.degrees(Rotation.from_matrix(origin[:3, :3].T@endpoint[:3, :3]).magnitude())),
            'total_joint_change_deg': np.degrees(points[-1]-command).tolist(),
            'largest_adjacent_joint_change_rad': float(np.max(abs(np.diff(points, axis=0)))),
            'model_checks': checks, 'invalid_model_samples': invalid,
            'model_collision_free': not invalid,
            'gravity_scaled_peak_abs_nm': peak.tolist(),
            'gravity_caps_nm': [6, 6, 3.5, 3.5, 2, 1.5, 1.5],
            'gravity_no_clipping_predicted': bool(np.all(peak < [6, 6, 3.5, 3.5, 2, 1.5, 1.5])),
            'command_xyz_min_m': model_samples.min(axis=0).tolist(),
            'command_xyz_max_m': model_samples.max(axis=0).tolist(),
            'camera_bracket_and_real_environment_not_independently_verified': True,
            'physical_trajectory_verified': False,
            'requires_separate_review_and_fresh_state_before_any_execution': True}
        if args.fresh_20mm:
            from run_stage3_observation_restore_once import sample_spatial_path
            folder = args.output_directory or ROOT / 'logs/normal_horizontal_20mm_20261027'
            assert not folder.exists()
            samples = np.array([sample_spatial_path(points, 10*f**3-15*f**4+6*f**5) for f in np.linspace(0,1,401)])
            max_speed = float(np.max(abs(np.diff(samples,axis=0)))/.02)
            assert max_speed < .15 and np.max(abs(np.diff(samples,axis=0))) <= .012
            assert report['model_collision_free'] and report['gravity_no_clipping_predicted']
            folder.mkdir()
            reference = folder / 'planned_checkpoint.json'
            reference.write_text(json.dumps({'kind':'planned_endpoint_not_recorded_demonstration', 'state':{'joints_rad':{f'joint_{i+1}':float(v) for i,v in enumerate(points[-1])}}}, indent=2))
            report.update(target_rad=points[-1].tolist(), reference_file=str(reference),
                          spatial_waypoints_rad=points.tolist(),
                          segments=[{'target_rad':points[-1].tolist(), 'duration_sec':8}],
                          no_descent_or_gripper=True, baseline_observation_sec=5,
                          post_exit_observation_sec=10, sampled_max_joint_speed_rad_s=max_speed,
                          execution_scope='Model planning only; execution requires separate approval and fresh state')
            (folder/'preflight.json').write_text(json.dumps(baseline, indent=2))
            output = folder / 'plan.json'
        else:
            output = ROOT / 'logs/normal_horizontal_review_20261027.json'
        with output.open('x') as stream: json.dump(report, stream, indent=2)
        print(json.dumps({k: v for k, v in report.items() if k != 'waypoints_rad'}, indent=2))
    finally:
        if node is not None: node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()
