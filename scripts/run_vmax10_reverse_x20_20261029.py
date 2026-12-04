#!/usr/bin/env python3
"""One screened reverse reference path; publisher stop is not an emergency stop."""
import argparse
import hashlib
import json
import socket
import struct
import threading
import time
from pathlib import Path
import sys

import rclpy
from rclpy.node import Node
from std_msgs.msg import Float64MultiArray

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.run_stage3_observation_restore_once import sample_spatial_path
from src.alignment.left_feedback_guard import LeftFeedbackGuard


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--execute', action='store_true')
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if not args.execute or args.output.exists():
        parser.error('Explicit --execute and a new output path are required')
    plan_path = ROOT / 'logs/vmax10_reverse_x20_plan_review02_20261029/plan.json'
    plan = json.loads(plan_path.read_text())
    manifest = json.loads((ROOT / 'generated/stage3_vmax10_left_readonly_20261029/staging/manifest.json').read_text())
    library = Path(manifest['library'])
    assert hashlib.sha256(library.read_bytes()).hexdigest() == manifest['library_sha256']
    loaded = []
    for path in Path('/proc').glob('[0-9]*/maps'):
        try:
            if str(library) in path.read_text():
                loaded.append(path.parent.name)
        except (PermissionError, FileNotFoundError, ProcessLookupError):
            pass
    assert len(loaded) == 1, 'Candidate library not uniquely loaded'
    assert not plan['execution_allowed'] and plan['model_collision_free'] and plan['model_checks'] >= 924
    assert plan['gravity_no_clipping_predicted'] and len(plan['segments']) == 1
    assert plan['segments'][0]['duration_sec'] == 8 and plan['no_descent_or_gripper']
    assert time.time() - plan_path.stat().st_mtime < 300, 'Screen expired'
    start, endpoint = plan['command_start_rad'], plan['segments'][0]['target_rad']
    waypoints = plan['spatial_waypoints_rad']
    assert len(waypoints) >= 2 and max(abs(a - b) for a, b in zip(waypoints[0], start)) < 1e-10
    assert max(abs(a - b) for a, b in zip(waypoints[-1], endpoint)) < 1e-10
    assert max(abs(b - a) for left, right in zip(waypoints, waypoints[1:]) for a, b in zip(left, right)) <= .012
    left_guard = LeftFeedbackGuard(tuple(plan['left_actual_rad']), .2, .02)
    lock, stop = threading.Lock(), threading.Event()
    state = {'left': {}, 'right': {}, 'commands': {}, 'left_commands': 0}
    rows = []
    phase = ['preflight']

    def listener(interface):
        with socket.socket(socket.PF_CAN, socket.SOCK_RAW, socket.CAN_RAW) as bus:
            bus.setsockopt(socket.SOL_CAN_RAW, socket.CAN_RAW_FD_FRAMES, 1)
            bus.bind((interface,))
            bus.settimeout(.05)
            while not stop.is_set():
                try:
                    packet = bus.recv(72)
                except socket.timeout:
                    continue
                ident, size = struct.unpack_from('=IB', packet)
                ident &= 0x1fffffff
                data, now = packet[8:8 + size], time.monotonic()
                if len(data) != 8:
                    continue
                with lock:
                    if 17 <= ident <= 23 and data[0] & 15 == ident - 16:
                        state['left' if interface == 'can1' else 'right'][ident - 16] = (
                            now, data[0] >> 4, int.from_bytes(data[1:3], 'big') * 25 / 65535 - 12.5)
                    elif 1 <= ident <= 7 and data[:7] != b'\xff' * 7:
                        if interface == 'can1':
                            state['left_commands'] += 1
                        else:
                            state['commands'][ident] = (now, int.from_bytes(data[:2], 'big') * 25 / 65535 - 12.5)
                    else:
                        continue
                    rows.append({'t': now, 'phase': phase[0], 'bus': interface, 'id': ident, 'data': data.hex()})

    threads = [threading.Thread(target=listener, args=(interface,), daemon=True) for interface in ('can0', 'can1')]
    for thread in threads:
        thread.start()
    rclpy.init()
    node = Node('vmax10_partial_interruption_trial')
    pub = node.create_publisher(Float64MultiArray, '/right_forward_position_controller/commands', 10)
    result = {'completed': False, 'fault': None, 'execution_authorized_only_reverse_x20': True,
              'stop_semantics': 'publication ceases; driver retains last reference, not an emergency stop'}

    def check():
        with lock:
            now = time.monotonic()
            reason = left_guard.check(now, state['left'])
            if reason or state['left_commands']:
                raise RuntimeError(reason or 'unexpected_left_command')
            if len(state['right']) != 7 or len(state['commands']) != 7:
                raise RuntimeError('right_feedback_incomplete')
            if any(now - state['right'][i][0] > .2 or state['right'][i][1] != 1 or
                   now - state['commands'][i][0] > .2 for i in range(1, 8)):
                raise RuntimeError('right_feedback_stale_or_disabled')
            actual = [state['right'][i][2] for i in range(1, 8)]
            command = [state['commands'][i][1] for i in range(1, 8)]
            if max(abs(a - b) for a, b in zip(actual, command)) > .06:
                raise RuntimeError('right_tracking_deviation')
            return actual, command

    try:
        time.sleep(.5)
        assert node.count_subscribers('/right_forward_position_controller/commands') == 1, 'Unexpected subscriber count'
        assert node.count_publishers('/right_forward_position_controller/commands') == 1, 'Another command publisher detected'
        q, c = check()
        assert max(abs(a - b) for a, b in zip(q, plan['actual_start_rad'])) < .003, 'Actual start changed; re-review required'
        assert max(abs(a - b) for a, b in zip(c, start)) < .0004, 'Retained reference changed'
        phase[0] = 'motion'
        begin = time.monotonic()
        while True:
            elapsed = time.monotonic() - begin
            if elapsed >= 8.0:
                break
            check()
            message = Float64MultiArray()
            f = elapsed / 8.0
            smooth = 10 * f**3 - 15 * f**4 + 6 * f**5
            message.data = sample_spatial_path(waypoints, smooth).tolist()
            pub.publish(message)
            rclpy.spin_once(node, timeout_sec=0)
            time.sleep(.02)
        node.destroy_publisher(pub)
        phase[0] = 'post_publish'
        end = time.monotonic() + 10
        while time.monotonic() < end:
            check()
            time.sleep(.02)
        result['completed'] = True
    except Exception as error:
        result['fault'] = str(error)
    finally:
        stop.set()
        for thread in threads:
            thread.join(1)
        node.destroy_node()
        rclpy.shutdown()
        result['rows'] = rows
        with args.output.open('x') as file:
            json.dump(result, file, indent=2)
        print(json.dumps({k: v for k, v in result.items() if k != 'rows'}, indent=2))
    return 0 if result['completed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
