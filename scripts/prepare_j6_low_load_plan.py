"""Prepare one low-pose J6 reference approach; never publish robot commands."""
import argparse
import json
import socket
import struct
import time
from pathlib import Path

import numpy as np
import rclpy
from moveit_msgs.srv import GetStateValidity
from sensor_msgs.msg import JointState
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from controllers.serial_chain_kinematics import SerialChainKinematics


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--positive', action='store_true')
    args = parser.parse_args()
    folder = ROOT / ('logs/j6_low_load_positive_20261027' if args.positive else 'logs/j6_low_load_approach_20261027')
    assert not folder.exists(), 'Single preparation only'
    actual, commands = {}, {}
    with socket.socket(socket.PF_CAN, socket.SOCK_RAW, socket.CAN_RAW) as bus:
        bus.setsockopt(socket.SOL_CAN_RAW, socket.CAN_RAW_FD_FRAMES, 1)
        bus.bind(('can0',))
        bus.settimeout(.2)
        deadline = time.monotonic() + 2
        while time.monotonic() < deadline:
            frame = bus.recv(72)
            ident, size = struct.unpack_from('=IB', frame)
            data = frame[8:8 + size]
            if size != 8:
                continue
            if 17 <= ident <= 23:
                assert data[0] >> 4 == 1
                actual[ident - 17] = (time.monotonic(), int.from_bytes(data[1:3], 'big') * 25 / 65535 - 12.5)
            elif 1 <= ident <= 7 and data[:7] != b'\xff' * 7:
                commands[ident - 1] = (time.monotonic(), int.from_bytes(data[:2], 'big') * 25 / 65535 - 12.5)
    assert len(actual) == len(commands) == 7
    assert all(time.monotonic() - v[0] < .25 for v in [*actual.values(), *commands.values()])
    q = np.array([actual[i][1] for i in range(7)])
    c = np.array([commands[i][1] for i in range(7)])
    old = json.loads((ROOT / 'logs/j6_direction_20261026_162236/analysis.json').read_text())
    if args.positive:
        preparation = json.loads((ROOT / 'logs/j6_low_load_approach_20261027/execution.json').read_text())
        assert preparation['completed'] and preparation['fault'] is None
        samples = preparation['samples']
        tail = np.array([r['actual_rad'] for r in samples if r['t'] >= samples[-1]['t'] - 5])
        assert np.max(np.ptp(tail, axis=0)) < .003
        assert np.max(abs(q - np.array(samples[-1]['actual_rad']))) < .003
        assert np.max(abs(c - np.array(samples[-1]['command_rad']))) < .0004
        assert abs(c[5] - old['negative']['end_command_rad']) < .0004
        assert np.max(abs(q - c)) < .06
    else:
        assert np.max(abs(q - c)) < .003
        assert all(abs(v) < b for v, b in zip(q, [.4, .4, .6, .4, 1.5, .6, 1]))
    target = c.copy()
    target[5] = old['positive' if args.positive else 'negative']['end_command_rad']
    if args.positive:
        assert 0 < target[5] - c[5] < .041
        assert target[5] > q[5]
    assert abs(target[5] - c[5]) < .9
    left = json.loads((ROOT / 'logs/j6_low_load_precheck_20261027_01.json').read_text())['buses']['can1']['joints_rad']
    kin = SerialChainKinematics.from_urdf_file(ROOT / 'generated/v10_bimanual_stock_gravity.urdf', 'right')
    rclpy.init()
    node = rclpy.create_node('prepare_j6_low_load_model_only')
    try:
        client = node.create_client(GetStateValidity, '/check_state_validity')
        assert client.wait_for_service(timeout_sec=5)
        checks, invalid = 0, []
        for origin in (q, c):
            for f in np.linspace(0, 1, 243):
                values = origin + f * (target - origin)
                assert kin.within_limits(values, .02)
                req = GetStateValidity.Request()
                req.group_name = ''
                req.robot_state.is_diff = False
                req.robot_state.joint_state = JointState(
                    name=[f'openarm_{side}_joint{i}' for side in ('left', 'right') for i in range(1, 8)],
                    position=list(left) + values.tolist())
                future = client.call_async(req)
                rclpy.spin_until_future_complete(node, future, timeout_sec=5)
                assert future.done() and future.result() is not None
                checks += 1
                if not future.result().valid:
                    invalid.append({'fraction': float(f), 'contacts': [str(x) for x in future.result().contacts]})
        folder.mkdir()
        reference = folder / 'reference.json'
        reference.write_text(json.dumps({'state': {'joints_rad': {f'joint_{i+1}': float(v) for i, v in enumerate(target)}}}, indent=2))
        plan = {'actual_start_rad': q.tolist(), 'command_start_rad': c.tolist(),
                'target_rad': target.tolist(), 'reference_file': str(reference),
                'model_checks': checks, 'model_collision_free': not invalid, 'invalid': invalid,
                'no_descent_or_gripper': True,
                'segments': [{'target_rad': target.tolist(), 'duration_sec': 4 if args.positive else 14}],
                'purpose': 'J6 only positive reference comparison with unmatched actual start' if args.positive else 'J6 only approach to old negative reference in current low arm configuration',
                'strict_same_actual_start_comparison': False,
                'left_snapshot': 'logs/j6_low_load_precheck_20261027_01.json',
                'physical_collision_clearance_independently_verified': False}
        (folder / 'plan.json').write_text(json.dumps(plan, indent=2))
        print(json.dumps(plan, indent=2))
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()
