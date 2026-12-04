#!/usr/bin/env python3
"""Read live CAN feedback and screen the archived low-to-air reentry; no actuator command."""
import argparse
import json
import socket
import struct
import sys
import time
from pathlib import Path

import numpy as np
import rclpy
import PyKDL as kdl
from moveit_msgs.srv import GetStateValidity
from sensor_msgs.msg import JointState

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from controllers.serial_chain_kinematics import SerialChainKinematics
from calibration.homing_hardware import make_gravity_chain


def capture(bus_name, duration=3.0):
    samples = []
    state = {}
    with socket.socket(socket.PF_CAN, socket.SOCK_RAW, socket.CAN_RAW) as bus:
        bus.setsockopt(socket.SOL_CAN_RAW, socket.CAN_RAW_FD_FRAMES, 1)
        bus.bind((bus_name,))
        bus.settimeout(.2)
        end = time.monotonic() + duration
        while time.monotonic() < end:
            try:
                packet = bus.recv(72)
            except socket.timeout:
                continue
            ident, size = struct.unpack_from('=IB', packet)
            ident &= 0x1fffffff
            data = packet[8:8 + size]
            now = time.monotonic()
            if size != 8:
                continue
            if 17 <= ident <= 23 and data[0] & 15 == ident - 16:
                state[('actual', ident - 16)] = (now, data[0] >> 4, int.from_bytes(data[1:3], 'big') * 25 / 65535 - 12.5)
            elif 1 <= ident <= 7 and data[:7] != b'\xff' * 7:
                state[('command', ident)] = (now, int.from_bytes(data[:2], 'big') * 25 / 65535 - 12.5)
            if all(('actual', j) in state for j in range(1, 8)) and all(now - state[('actual', j)][0] < .15 for j in range(1, 8)):
                samples.append((now, [state[('actual', j)][2] for j in range(1, 8)]))
    if len(samples) < 10 or samples[-1][0] - samples[0][0] < duration - .3:
        raise RuntimeError(f'{bus_name}: insufficient continuous feedback')
    actual = np.asarray([s[1] for s in samples])
    command = [state[('command', j)][1] for j in range(1, 8)] if all(('command', j) in state for j in range(1, 8)) else None
    completed = time.monotonic()
    return {'actual_rad': actual[-1].tolist(), 'actual_span_rad': np.ptp(actual, axis=0).tolist(),
            'command_rad': command, 'states': [state[('actual', j)][1] for j in range(1, 8)],
            'capture_completed_monotonic': completed,
            'feedback_age_sec': [completed - state[('actual', j)][0] for j in range(1, 8)],
            'command_age_sec': ([completed - state[('command', j)][0] for j in range(1, 8)]
                                if command is not None else None)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    historical = json.loads((ROOT / 'logs/j1kp80_reentry_screen_20261029/plan.json').read_text())
    right, left = capture('can0'), capture('can1')
    if right['states'] != [1]*7 or left['states'] != [0]*7:
        raise RuntimeError('Unexpected motor state')
    if max(right['actual_span_rad'] + left['actual_span_rad']) > .003:
        raise RuntimeError('Start is moving; cannot screen a stable path')
    if right['command_rad'] is None or max(abs(a-b) for a,b in zip(right['command_rad'], right['actual_rad'])) > .01:
        raise RuntimeError('Right reference is missing or too far from actual')
    targets = [segment['target_rad'] for segment in historical['segments']]
    kin = SerialChainKinematics.from_urdf_file(ROOT / 'generated/v10_bimanual_stock_gravity.urdf', 'right')
    gravity_chain = make_gravity_chain(ROOT / 'generated/v10_bimanual_stock_gravity.urdf')
    gravity = kdl.ChainDynParam(gravity_chain, kdl.Vector(0, 0, -9.81))
    torque_peaks = np.zeros(7)
    z_values = []
    rclpy.init()
    node = rclpy.create_node('screen_fixed_baseline_reentry_readonly')
    invalid = []
    checks = 0
    try:
        client = node.create_client(GetStateValidity, '/check_state_validity')
        if not client.wait_for_service(timeout_sec=5):
            raise RuntimeError('MoveIt state validity service unavailable')
        names = [f'openarm_{side}_joint{j}' for side in ('left', 'right') for j in range(1, 8)]
        for seed_kind in ('command_rad', 'actual_rad'):
            previous = np.asarray(right[seed_kind], dtype=float)
            for segment, target in enumerate(targets):
                goal = np.asarray(target, dtype=float)
                for fraction in np.linspace(0, 1, 121):
                    q = previous + fraction * (goal - previous)
                    if not kin.within_limits(q, .02):
                        invalid.append({'seed': seed_kind, 'segment': segment, 'fraction': float(fraction), 'reason': 'joint_limit'})
                        continue
                    z_values.append(float(kin.forward(q)[2, 3]))
                    qa, torques = kdl.JntArray(7), kdl.JntArray(7)
                    for i, value in enumerate(q):
                        qa[i] = float(value)
                    gravity_status = gravity.JntToGravity(qa, torques)
                    if gravity_status < 0:
                        raise RuntimeError(f'Gravity model failed: status={gravity_status} seed={seed_kind} segment={segment} fraction={fraction}')
                    torque_peaks = np.maximum(torque_peaks, np.abs([torques[i] * .75 for i in range(7)]))
                    request = GetStateValidity.Request()
                    request.group_name = 'right_arm'
                    request.robot_state.is_diff = False
                    request.robot_state.joint_state = JointState(name=names, position=left['actual_rad'] + q.tolist())
                    future = client.call_async(request)
                    rclpy.spin_until_future_complete(node, future, timeout_sec=3)
                    checks += 1
                    if not future.done() or future.result() is None or not future.result().valid:
                        invalid.append({'seed': seed_kind, 'segment': segment, 'fraction': float(fraction), 'reason': 'invalid_or_timeout'})
                previous = goal
    finally:
        node.destroy_node()
        rclpy.shutdown()
    report = {'offline_screen_only': True, 'execution_allowed': False, 'right': right, 'left': left,
              'targets_rad': targets, 'durations_sec': [s['duration_sec'] for s in historical['segments']],
              'model_checks': checks, 'invalid': invalid[:20], 'invalid_count': len(invalid),
              'model_tcp_z_range_m': [min(z_values), max(z_values)],
              'gravity_requested_peak_abs_nm': torque_peaks.tolist(),
              'gravity_limits_nm': [6, 6, 3.5, 3.5, 2, 1.5, 1.5],
              'gravity_no_clipping_predicted': bool(np.all(torque_peaks <= [6, 6, 3.5, 3.5, 2, 1.5, 1.5])),
              'limitations': 'No camera bracket reported. Model collision and gravity were checked, but real-object clearance, model fidelity, and physical stop/hold remain unverified. Not an executable plan.'}
    with args.output.open('x') as output:
        json.dump(report, output, indent=2)
    print(json.dumps({k:v for k,v in report.items() if k not in ('right','left','targets_rad')}, indent=2))


if __name__ == '__main__':
    main()
