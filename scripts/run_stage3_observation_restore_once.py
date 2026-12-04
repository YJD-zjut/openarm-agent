"""Execute the single reviewed observation restoration, without hand commands."""
import hashlib
import argparse
import importlib.util
import json
import socket
import struct
import threading
import time
from pathlib import Path

import numpy as np
import rclpy


def sample_spatial_path(points, fraction):
    points = np.asarray(points, float)
    assert points.ndim == 2 and points.shape[1] == 7 and len(points) >= 2
    assert np.isfinite(points).all() and np.isfinite(fraction) and 0 <= fraction <= 1
    position = fraction * (len(points) - 1)
    index = min(int(position), len(points) - 2)
    weight = position - index
    return points[index] + weight * (points[index + 1] - points[index])


def main():
    root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser()
    parser.add_argument('--directory', type=Path, default=root / 'logs/stage3_observation_restore_20261023_1633')
    parser.add_argument('--driver-pid', type=int, default=15810)
    parser.add_argument('--deployment-manifest', type=Path)
    args = parser.parse_args()
    directory = args.directory
    plan = json.loads((directory / 'plan.json').read_text())
    assert plan['model_collision_free'] and plan['model_checks'] >= 484
    assert plan['no_descent_or_gripper'] and not (directory / 'execution.json').exists()
    start = np.array(plan['command_start_rad'])
    actual_start = np.array(plan['actual_start_rad'])
    target = np.array(plan['target_rad'])
    reference = json.loads(Path(plan['reference_file']).read_text())
    assert target.tolist() == [reference['state']['joints_rad'][f'joint_{i}'] for i in range(1, 8)]
    manifest_path = args.deployment_manifest or root / 'generated/stage3_recovery_20261023/staging/manifest.json'
    manifest = json.loads(manifest_path.read_text())
    library = Path(manifest['library'])
    assert hashlib.sha256(library.read_bytes()).hexdigest() == manifest['library_sha256']
    assert str(library) in Path(f'/proc/{args.driver_pid}/maps').read_text()
    segments = plan.get('segments', [{'target_rad': target.tolist(), 'duration_sec': 14}])
    waypoints = np.array([start.tolist()] + [segment['target_rad'] for segment in segments])
    spatial_path = plan.get('spatial_waypoints_rad')
    if spatial_path is not None:
        assert len(segments) == 1, 'Spatial path is one reviewed stage only'
        waypoints = np.asarray(spatial_path, float)
        sample_spatial_path(waypoints, 0.)
        assert np.max(abs(waypoints[0] - start)) < 1e-12
        assert np.max(abs(np.diff(waypoints, axis=0))) <= .012
    assert np.allclose(waypoints[-1], target, atol=1e-12)
    command_lower, command_upper = waypoints.min(axis=0), waypoints.max(axis=0)
    source = root / 'generated/stage3_recovery_20261023/evidence/send_joint_target_retained.py'
    assert hashlib.sha256(source.read_bytes()).hexdigest() == 'd168561b1ceb11f43bc1d52f4a00fe8bb93cc8f30f1a2cef58dd759895859c39'
    spec = importlib.util.spec_from_file_location('retained_sender', source)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    lock = threading.Lock()
    stopped = threading.Event()
    actual, commands = {}, {}
    trace = []
    phase = ['preflight']
    sock = socket.socket(socket.PF_CAN, socket.SOCK_RAW, socket.CAN_RAW)
    sock.setsockopt(socket.SOL_CAN_RAW, socket.CAN_RAW_FD_FRAMES, 1)
    sock.bind(('can0',))
    sock.settimeout(.1)

    def read():
        with (directory / 'can.jsonl').open('x') as output:
            while not stopped.is_set():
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
                        actual[ident - 17] = (now, int.from_bytes(data[1:3], 'big') * 25 / 65535 - 12.5, data[0] >> 4)
                    elif 1 <= ident <= 7 and len(data) == 8 and data[:7] != b'\xff' * 7:
                        commands[ident - 1] = (now, int.from_bytes(data[:2], 'big') * 25 / 65535 - 12.5)
                    else:
                        continue
                output.write(json.dumps({'t': now, 'phase': phase[0], 'id': ident, 'data': data.hex()}) + '\n')

    def check():
        with lock:
            now = time.monotonic()
            assert len(actual) == len(commands) == 7, 'Incomplete feedback'
            assert all(now - actual[i][0] < .2 and actual[i][2] == 1 for i in range(7)), 'Feedback stale or disabled'
            assert all(now - commands[i][0] < .2 for i in range(7)), 'Command stream stale'
            q = np.array([actual[i][1] for i in range(7)])
            c = np.array([commands[i][1] for i in range(7)])
            assert np.max(abs(q - c)) < .22, 'Tracking deviation exceeds trial guard'
            assert np.all(c >= command_lower - .001) and np.all(c <= command_upper + .001), 'Unexpected command'
            assert np.all(q >= np.minimum(actual_start, command_lower) - .05) and np.all(q <= np.maximum(actual_start, command_upper) + .05), 'Actual outside trial corridor'
            trace.append({'t': now, 'phase': phase[0], 'actual_rad': q.tolist(), 'command_rad': c.tolist()})
            return q, c

    thread = threading.Thread(target=read, daemon=True)
    thread.start()
    rclpy.init()
    node = module.JointTargetSender('right', target.tolist(), 50, 14, 12)
    result = {'completed': False, 'fault': None, 'exit_behavior': 'No disable, unloading or automatic return; driver retains last reference'}
    try:
        time.sleep(.5)
        q, c = check()
        assert np.max(abs(q - actual_start)) < .003 and np.max(abs(c - start)) < .0004, 'Initial state changed'
        node._wait_for_current_joints()
        assert node.count_publishers('/right_forward_position_controller/commands') == 1
        baseline_seconds = plan.get('baseline_observation_sec', 0)
        assert baseline_seconds in (0, 5)
        if baseline_seconds:
            phase[0] = 'baseline'
            end = time.monotonic() + baseline_seconds
            while time.monotonic() < end:
                check()
                rclpy.spin_once(node, timeout_sec=0)
                time.sleep(.02)
            baseline = np.array([r['actual_rad'] for r in trace if r['phase'] == 'baseline'])
            assert np.max(np.ptp(baseline, axis=0)) < .003, 'Baseline moving; no motion'
        segment_start = start
        for index, segment in enumerate(segments):
            phase[0] = f'restore_segment_{index+1}'
            endpoint = np.array(segment['target_rad'])
            duration = segment['duration_sec']
            assert 4 <= duration <= 30
            for fraction in np.linspace(0, 1, int(duration * 50) + 1):
                check()
                smooth = 10 * fraction**3 - 15 * fraction**4 + 6 * fraction**5
                command = sample_spatial_path(spatial_path, smooth) if spatial_path is not None else segment_start + smooth * (endpoint - segment_start)
                node._publish_target(command.tolist(), .02)
            end = time.monotonic() + 3
            while time.monotonic() < end:
                check()
                node._publish_target(endpoint.tolist(), .02)
            segment_start = endpoint
        phase[0] = 'endpoint_observation'
        end = time.monotonic() + 12
        while time.monotonic() < end:
            check()
            node._publish_target(target.tolist(), .02)
        post_seconds = plan.get('post_exit_observation_sec', 0)
        assert post_seconds in (0, 10)
        if post_seconds:
            node.destroy_publisher(node.publisher)
            phase[0] = 'after_publisher_exit'
            end = time.monotonic() + post_seconds
            while time.monotonic() < end:
                check()
                rclpy.spin_once(node, timeout_sec=0)
                time.sleep(.02)
        result['completed'] = True
    except Exception as error:
        result['fault'] = str(error)
    finally:
        stopped.set()
        thread.join(1)
        sock.close()
        node.destroy_node()
        rclpy.shutdown()
        result['samples'] = trace
        (directory / 'execution.json').write_text(json.dumps(result, indent=2))
        print(json.dumps({key: value for key, value in result.items() if key != 'samples'}), flush=True)


if __name__ == '__main__':
    main()
