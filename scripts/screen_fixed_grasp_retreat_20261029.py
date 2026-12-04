"""Review the historical observation path from current passive CAN feedback only."""
import copy
import argparse
import json
from pathlib import Path
import socket
import struct
import sys
import time

import numpy as np
import rclpy
from moveit_msgs.srv import GetStateValidity
from sensor_msgs.msg import JointState

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from controllers.serial_chain_kinematics import SerialChainKinematics


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    profiles = parser.add_mutually_exclusive_group()
    profiles.add_argument('--gravity-candidate', action='store_true')
    profiles.add_argument('--j4-kp5808', action='store_true')
    args = parser.parse_args()
    gravity_mode = True
    folder = ROOT / 'logs/fixed_grasp_retreat_screen_20261029'
    assert not folder.exists(), 'Single preparation only'
    actual, commands, trace = {}, {}, []
    with socket.socket(socket.PF_CAN, socket.SOCK_RAW, socket.CAN_RAW) as bus:
        bus.setsockopt(socket.SOL_CAN_RAW, socket.CAN_RAW_FD_FRAMES, 1)
        bus.bind(('can0',))
        bus.settimeout(.2)
        end = time.monotonic() + 5
        while time.monotonic() < end:
            packet = bus.recv(72)
            ident, size = struct.unpack_from('=IB', packet)
            data = packet[8:8 + size]
            now = time.monotonic()
            if size != 8:
                continue
            if 17 <= ident <= 23:
                assert data[0] >> 4 == 1, 'Motor not enabled'
                actual[ident - 17] = (now, int.from_bytes(data[1:3], 'big') * 25 / 65535 - 12.5)
            elif 1 <= ident <= 7 and data[:7] != b'\xff' * 7:
                commands[ident - 1] = (now, int.from_bytes(data[:2], 'big') * 25 / 65535 - 12.5)
            if len(actual) == len(commands) == 7:
                assert all(now - x[0] < .2 for x in [*actual.values(), *commands.values()])
                trace.append({'t': now, 'actual': [actual[i][1] for i in range(7)],
                              'command': [commands[i][1] for i in range(7)]})
    assert trace and trace[-1]['t'] - trace[0]['t'] > 4
    assert np.max(np.ptp([r['actual'] for r in trace], axis=0)) < .003, 'Actual moving'
    assert np.max(np.ptp([r['command'] for r in trace], axis=0)) < .0004, 'Reference moving'
    q, c = np.array(trace[-1]['actual']), np.array(trace[-1]['command'])
    prior = json.loads((ROOT / 'logs/j1kp80_reverse_x20_execution_20261029_01.json').read_text())
    assert prior['completed'] and prior['fault'] is None
    last = {row['id']: row for row in prior['rows'] if row['bus'] == 'can0' and row['phase'] == 'post_publish' and 1 <= row['id'] <= 7}
    assert len(last) == 7
    last_commands = np.array([int.from_bytes(bytes.fromhex(last[i]['data'])[:2], 'big') * 25 / 65535 - 12.5 for i in range(1, 8)])
    assert np.max(abs(c - last_commands)) < .0004, 'Retained reference changed since first segment'
    assert np.max(abs(q - c)) < .06
    historical_path = ROOT / 'logs/j1kp80_reentry_screen_20261029/plan.json'
    plan = copy.deepcopy(json.loads(historical_path.read_text()))
    plan['segments'] = [
        {'target_rad': plan['segments'][0]['target_rad'], 'duration_sec': 14},
        {'target_rad': plan['command_start_rad'], 'duration_sec': 12},
    ]
    plan['target_rad'] = plan['segments'][-1]['target_rad']
    plan.update(actual_start_rad=q.tolist(), command_start_rad=c.tolist(),
                model_checks=0, invalid=[], model_collision_free=False,
                reviewed_time=time.time(), purpose='Model-only retreat toward previous low start; no execution authorization',
                source_plan=str(historical_path), camera_geometry_included=False,
                left_state_source='20261027 precheck snapshot; left hardware remains unconfigured')
    left_file = ROOT / 'logs/left_before_grasp_retreat_20261029.json'
    left_data = json.loads(left_file.read_text())
    assert time.time() - left_file.stat().st_mtime < 120
    assert left_data['complete_fresh_disabled'] and left_data['continuous_disabled_feedback']
    assert left_data['command_frames'] == 0 and len(left_data['last_position_rad']) == 7
    left = left_data['last_position_rad']
    plan['left_actual_rad'] = left
    plan['left_state_source'] = str(left_file)
    plan['left_state_warning'] = 'Earlier five-second passive capture, not execution-time monitoring; execution not authorized.'
    plan['environment'] = 'Operator reports no surrounding obstacles; no table removal claim.'
    plan['bracket_removal_confirmed'] = True
    kin = SerialChainKinematics.from_urdf_file(ROOT / 'generated/v10_bimanual_stock_gravity.urdf', 'right')
    gravity_rows = []
    if gravity_mode:
        import PyKDL as kdl
        from calibration.homing_hardware import make_gravity_chain
        chain = make_gravity_chain(ROOT / 'generated/v10_bimanual_stock_gravity.urdf')
        solver = kdl.ChainDynParam(chain, kdl.Vector(0, 0, -9.81))
    rclpy.init()
    node = rclpy.create_node('review_observation_reentry_only')
    try:
        client = node.create_client(GetStateValidity, '/check_state_validity')
        assert client.wait_for_service(timeout_sec=5)
        for start in (q, c):
            previous = start
            for segment in plan['segments']:
                target = np.array(segment['target_rad'])
                for f in np.linspace(0, 1, 121):
                    values = previous + f * (target - previous)
                    assert kin.within_limits(values, .02)
                    if gravity_mode:
                        qa, gravity = kdl.JntArray(7), kdl.JntArray(7)
                        for i, value in enumerate(values): qa[i] = float(value)
                        assert solver.JntToGravity(qa, gravity) >= 0
                        gravity_rows.append([gravity[i] * .75 for i in range(7)])
                    req = GetStateValidity.Request()
                    req.robot_state.is_diff = False
                    req.robot_state.joint_state = JointState(
                        name=[f'openarm_{side}_joint{i}' for side in ('left', 'right') for i in range(1, 8)],
                        position=list(left) + values.tolist())
                    future = client.call_async(req)
                    rclpy.spin_until_future_complete(node, future, timeout_sec=5)
                    assert future.done() and future.result() is not None
                    plan['model_checks'] += 1
                    if not future.result().valid:
                        plan['invalid'].append({'fraction': float(f), 'target': target.tolist()})
                previous = target
        plan['model_collision_free'] = not plan['invalid']
        if gravity_mode:
            gravity = np.array(gravity_rows)
            limits = np.array([6., 6., 3.5, 3.5, 2., 1.5, 1.5])
            plan['gravity_requested_peak_abs_nm'] = np.max(abs(gravity), axis=0).tolist()
            plan['gravity_limit_nm'] = limits.tolist()
            plan['gravity_no_clipping_predicted'] = bool(np.all(abs(gravity) <= limits))
            assert plan['gravity_no_clipping_predicted'], 'Existing feedforward limits would clip; no motion authorized'
        folder.mkdir()
        (folder / 'preflight.json').write_text(json.dumps(trace, indent=2))
        (folder / 'plan.json').write_text(json.dumps(plan, indent=2))
        print(json.dumps(plan, indent=2))
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()
