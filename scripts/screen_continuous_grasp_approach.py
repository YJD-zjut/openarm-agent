#!/usr/bin/env python3
"""Model-only approach screen from a retained reference; never commands hardware."""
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
    output = ROOT / 'logs/fixed_grasp_open_continuous_screen_20261029.json'
    if output.exists():
        raise RuntimeError('Output exists; preserve prior result')
    old = json.loads((ROOT / 'logs/fixed_grasp_open_observation_plan_20261029/01_restore_observation.json').read_text())
    left_file = ROOT / 'logs/left_before_grasp_open_continuous_20261029.json'
    left = json.loads(left_file.read_text())
    assert time.time() - left_file.stat().st_mtime < 120
    assert left['complete_fresh_disabled'] and left['continuous_disabled_feedback'] and left['command_frames'] == 0
    actual, command, samples = {}, {}, []
    with socket.socket(socket.PF_CAN, socket.SOCK_RAW, socket.CAN_RAW) as bus:
        bus.setsockopt(socket.SOL_CAN_RAW, socket.CAN_RAW_FD_FRAMES, 1)
        bus.bind(('can0',))
        bus.settimeout(.2)
        end = time.monotonic() + 5
        while time.monotonic() < end:
            packet = bus.recv(72)
            ident, size = struct.unpack_from('=IB', packet)
            data, now = packet[8:8 + size], time.monotonic()
            if size != 8:
                continue
            if 17 <= ident <= 23:
                assert data[0] >> 4 == 1
                actual[ident - 17] = (now, int.from_bytes(data[1:3], 'big') * 25 / 65535 - 12.5)
            elif 1 <= ident <= 7 and data[:7] != b'\xff' * 7:
                command[ident - 1] = (now, int.from_bytes(data[:2], 'big') * 25 / 65535 - 12.5)
            if len(actual) == len(command) == 7:
                assert all(now - row[0] < .2 for row in [*actual.values(), *command.values()])
                samples.append(([actual[i][1] for i in range(7)], [command[i][1] for i in range(7)]))
    assert len(samples) > 100
    assert np.max(np.ptp([s[0] for s in samples], axis=0)) < .003
    assert np.max(np.ptp([s[1] for s in samples], axis=0)) < .0004
    q, c = map(np.array, samples[-1])
    raw = np.array([point['positions_rad'] for point in old['points']])
    assert np.max(abs(raw[0] - q)) < .003, 'Actual state changed since old model plan'
    assert np.max(abs(q - c)) < .06
    times = np.array([point['time_from_start_sec'] for point in old['points']])
    assert times[-1] > 0 and np.all(np.diff(times) > 0)
    # Gradually remove the start offset while preserving the old terminal goal.
    points = raw + (1 - times[:, None] / times[-1]) * (c - raw[0])
    assert np.max(abs(points[0] - c)) < 1e-10
    kin = SerialChainKinematics.from_urdf_file(ROOT / 'generated/v10_bimanual_stock_gravity.urdf', 'right')
    rclpy.init()
    node = rclpy.create_node('continuous_grasp_approach_screen')
    invalid, checks = [], 0
    try:
        client = node.create_client(GetStateValidity, '/check_state_validity')
        assert client.wait_for_service(timeout_sec=5)
        # Check both commanded geometry and an initial-feedback-offset proxy.
        for proxy in (False, True):
            previous = points[0]
            for index, endpoint in enumerate(points[1:]):
                count = max(1, int(np.ceil(np.max(abs(endpoint - previous)) / .005)))
                for fraction in np.linspace(0, 1, count + 1):
                    value = previous + fraction * (endpoint - previous)
                    if proxy:
                        value = value + (q - c)
                    assert kin.within_limits(value, .02)
                    for opening in (0., .044):
                        req = GetStateValidity.Request()
                        req.robot_state.is_diff = False
                        req.robot_state.joint_state = JointState(
                            name=[f'openarm_{side}_joint{i}' for side in ('left', 'right') for i in range(1, 8)] +
                                 ['openarm_left_finger_joint1', 'openarm_right_finger_joint1'],
                            position=left['last_position_rad'] + value.tolist() + [opening, opening])
                        future = client.call_async(req)
                        rclpy.spin_until_future_complete(node, future, timeout_sec=5)
                        assert future.done() and future.result() is not None
                        checks += 1
                        if not future.result().valid:
                            invalid.append({'proxy': proxy, 'segment': index, 'fraction': float(fraction),
                                            'opening': opening, 'contacts': [
                                                [contact.contact_body_1, contact.contact_body_2]
                                                for contact in future.result().contacts]})
                            break
                    if invalid:
                        break
                if invalid:
                    break
            if invalid:
                break
        result = {'plan_only': True, 'execution_authorized': False,
                  'physical_environment_verified': False, 'source': 'historical observation plan',
                  'table': 'historical measured plane; actual current position not verified',
                  'left_source': str(left_file), 'actual_start_rad': q.tolist(), 'command_start_rad': c.tolist(),
                  'initial_offset_rad': (c - q).tolist(), 'points_rad': points.tolist(),
                  'original_times_sec': times.tolist(), 'checks': checks, 'invalid': invalid,
                  'model_collision_free': not invalid,
                  'limitations': 'Offset proxy is not predicted physical tracking; gravity and real gripper clearance not validated.'}
        with output.open('x') as file:
            json.dump(result, file, indent=2)
        print(json.dumps({k: v for k, v in result.items() if k not in ('points_rad', 'original_times_sec')}, indent=2))
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()
