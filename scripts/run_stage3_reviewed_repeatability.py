"""One reviewed air round trip using the retained Stage 3 sender."""
import importlib.util
import json
import socket
import struct
import threading
import time
from pathlib import Path

import numpy as np
import rclpy


def main():
    root = Path(__file__).resolve().parents[1]
    directory = root / 'logs/stage3_repeatability_20261023_162647'
    plan = json.loads((directory / 'plan.json').read_text())
    assert plan['operator_authorized_round_trip'] and plan['collision_free_in_current_model']
    assert not (directory / 'execution.json').exists(), 'Single trial only'
    home = np.array(plan['home_reference_rad'])
    away = np.array(plan['away_reference_rad'])
    baseline = np.array(plan['baseline_actual_rad'])
    lower = np.minimum(baseline, baseline + away - home) - .03
    upper = np.maximum(baseline, baseline + away - home) + .03
    latest = {}
    commands = {}
    lock = threading.Lock()
    stop = threading.Event()
    phase = ['preflight']
    rows = []
    sock = socket.socket(socket.PF_CAN, socket.SOCK_RAW, socket.CAN_RAW)
    sock.setsockopt(socket.SOL_CAN_RAW, socket.CAN_RAW_FD_FRAMES, 1)
    sock.bind(('can0',))
    sock.settimeout(.1)

    def read():
        with (directory / 'feedback.jsonl').open('x') as output:
            while not stop.is_set():
                try:
                    packet = sock.recv(72)
                except socket.timeout:
                    continue
                ident, size = struct.unpack_from('=IB', packet)
                ident &= 0x1fffffff
                data = packet[8:8 + size]
                now = time.monotonic()
                with lock:
                    if 17 <= ident <= 23 and len(data) >= 6:
                        q = int.from_bytes(data[1:3], 'big') * 25 / 65535 - 12.5
                        latest[ident - 17] = (now, q, data[0] >> 4)
                    elif 1 <= ident <= 7 and len(data) == 8 and data[:7] != b'\xff' * 7:
                        q = int.from_bytes(data[:2], 'big') * 25 / 65535 - 12.5
                        commands[ident - 1] = (now, q)
                    else:
                        continue
                output.write(json.dumps({'t': now, 'phase': phase[0], 'id': ident, 'data': data.hex()}) + '\n')

    def check():
        with lock:
            assert len(latest) == 7 and len(commands) == 7, 'Missing CAN feedback/reference'
            now = time.monotonic()
            q = np.array([latest[i][1] for i in range(7)])
            ref = np.array([commands[i][1] for i in range(7)])
            assert all(now - latest[i][0] < .2 and latest[i][2] == 1 for i in range(7)), 'Feedback stale/disabled'
            assert all(now - commands[i][0] < .2 for i in range(7)), 'Reference stale'
            assert np.all(q >= lower) and np.all(q <= upper), 'Actual outside reviewed corridor'
            assert np.all(ref >= np.minimum(home, away) - .001) and np.all(ref <= np.maximum(home, away) + .001), 'Unexpected command'
            rows.append({'t': now, 'phase': phase[0], 'actual': q.tolist(), 'reference': ref.tolist()})
            return q, ref

    thread = threading.Thread(target=read, daemon=True)
    thread.start()
    source = root / 'generated/stage3_recovery_20261023/evidence/send_joint_target_retained.py'
    spec = importlib.util.spec_from_file_location('retained', source)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    rclpy.init()
    node = module.JointTargetSender('right', home.tolist(), 50, 4, 12)
    result = {'completed': False, 'fault': None, 'exit_behavior': 'Retain last controller reference; no disable or automatic fault return'}
    try:
        time.sleep(.5)
        q, ref = check()
        assert np.max(np.abs(q - baseline)) < .003, 'Baseline changed'
        assert np.max(np.abs(ref - home)) < .0004, 'Initial command changed'
        assert node.count_publishers('/right_forward_position_controller/commands') == 1, 'Another publisher'
        node._wait_for_current_joints()

        def hold(label, target, seconds):
            phase[0] = label
            end = time.monotonic() + seconds
            while time.monotonic() < end:
                check()
                node._publish_target(target.tolist(), .02)

        def move(label, start, end):
            phase[0] = label
            for fraction in np.linspace(0, 1, 201):
                check()
                smooth = 10 * fraction**3 - 15 * fraction**4 + 6 * fraction**5
                node._publish_target((start + smooth * (end - start)).tolist(), .02)

        hold('baseline', home, 3)
        move('outbound', home, away)
        hold('away', away, 12)
        move('return', away, home)
        hold('returned', home, 12)
        result['completed'] = True
    except Exception as error:
        result['fault'] = str(error)
    finally:
        stop.set()
        thread.join(1)
        sock.close()
        node.destroy_node()
        rclpy.shutdown()
        result['samples'] = rows
        (directory / 'execution.json').write_text(json.dumps(result, indent=2))
        print(json.dumps({key: value for key, value in result.items() if key != 'samples'}), flush=True)


if __name__ == '__main__':
    main()
