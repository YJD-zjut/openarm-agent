"""Finite J6-only sign comparison through the retained Stage 3 interface."""
import argparse
import copy
import hashlib
import importlib.util
import json
import socket
import struct
import sys
import threading
import time
from pathlib import Path

import numpy as np
import rclpy
from moveit_msgs.srv import GetPlanningScene, GetStateValidity

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from controllers.serial_chain_kinematics import SerialChainKinematics


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--directory', type=Path, required=True)
    parser.add_argument('--driver-pid', type=int, default=10822)
    parser.add_argument('--deployment-manifest', type=Path,
                        default=ROOT / 'generated/stage3_kp_all_20261026/staging/manifest.json')
    parser.add_argument('--positive-comparison', action='store_true',
                        help='Establish the prior negative reference, then compare only its positive segment')
    parser.add_argument('--positive-step-only', action='store_true',
                        help='Measure the approved positive step from an already established negative reference; report unmatched starts')
    parser.add_argument('--load-comparison', action='store_true',
                        help='Establish the same reference and measure the positive target with changed payload; record starting differences')
    args = parser.parse_args()
    assert sum((args.positive_comparison, args.positive_step_only, args.load_comparison)) <= 1
    folder = args.directory
    plan = json.loads((folder / 'plan.json').read_text())
    assert not (folder / 'result.json').exists(), 'Single execution only'
    initial = np.array(plan['command_start_rad'])
    origin = np.array(plan['actual_start_rad'])
    targets = np.array(plan['targets_rad'])
    others = [0, 1, 2, 3, 4, 6]
    assert targets.shape == (2, 7) and np.all(targets[:, others] == initial[others])
    center = plan.get('target_center_rad', float(origin[5]))
    baseline_endpoint = None
    if args.positive_comparison or args.positive_step_only or args.load_comparison:
        baseline_folder = Path(plan['baseline_trial'])
        baseline_plan = json.loads((baseline_folder / 'plan.json').read_text())
        baseline_analysis = json.loads((baseline_folder / 'analysis.json').read_text())
        assert np.array_equal(targets, np.array(baseline_plan['targets_rad']))
        if args.load_comparison:
            assert np.array_equal(initial[others], np.array(baseline_plan['command_start_rad'])[others])
            baseline_endpoint = baseline_analysis['actual_start_rad'][5]
        elif args.positive_step_only:
            assert np.array_equal(initial, targets[0]), 'Positive-only step must start at established reference'
        else:
            assert np.array_equal(initial, np.array(baseline_plan['command_start_rad']))
        if baseline_endpoint is None:
            baseline_endpoint = baseline_analysis['negative_actual_rad'][5]
        assert abs(origin[5] - baseline_endpoint) < .01, 'Too far from prior negative endpoint'
    else:
        assert abs(center - origin[5]) < .01, 'Comparison baseline too far from original center'
    assert np.allclose(targets[:, 5] - center, [-.02, .02], atol=1e-12)
    assert .31261921110856683 <= targets[0, 5] < targets[1, 5] <= .7330052643625535
    manifest = json.loads(args.deployment_manifest.read_text())
    library = Path(manifest['library'])
    assert str(library) in Path(f'/proc/{args.driver_pid}/maps').read_text()
    assert hashlib.sha256(library.read_bytes()).hexdigest() == manifest['library_sha256']
    source = ROOT / 'generated/stage3_recovery_20261023/evidence/send_joint_target_retained.py'
    assert hashlib.sha256(source.read_bytes()).hexdigest() == 'd168561b1ceb11f43bc1d52f4a00fe8bb93cc8f30f1a2cef58dd759895859c39'
    spec = importlib.util.spec_from_file_location('retained_sender', source)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    kin = SerialChainKinematics.from_urdf_file(ROOT / 'generated/v10_bimanual_stock_gravity.urdf', 'right')
    rclpy.init()
    node = module.JointTargetSender('right', targets[-1].tolist(), 50, 6, 10)
    sock = socket.socket(socket.PF_CAN, socket.SOCK_RAW, socket.CAN_RAW)
    sock.setsockopt(socket.SOL_CAN_RAW, socket.CAN_RAW_FD_FRAMES, 1)
    sock.bind(('can0',))
    sock.settimeout(.1)
    lock, stop = threading.Lock(), threading.Event()
    actual, command, trace = {}, {}, []
    phase = ['preflight']
    lower = np.minimum(origin, np.minimum(initial, targets.min(axis=0))) - .01
    upper = np.maximum(origin, np.maximum(initial, targets.max(axis=0))) + .01
    command_low = np.minimum(initial, targets.min(axis=0)) - .0005
    command_high = np.maximum(initial, targets.max(axis=0)) + .0005
    result = {'completed': False, 'motion_sent': False, 'fault': None,
              'positive_comparison_only': args.positive_comparison,
              'positive_step_only': args.positive_step_only,
              'load_comparison': args.load_comparison,
              'exit_behavior': 'Retain last reference; no automatic return, disable or gain change'}

    def read():
        with (folder / 'can.jsonl').open('x') as output:
            while not stop.is_set():
                try:
                    packet = sock.recv(72)
                except socket.timeout:
                    continue
                ident, size = struct.unpack_from('=IB', packet)
                data = packet[8:8 + size]
                now = time.monotonic()
                with lock:
                    if 17 <= ident <= 23 and size == 8:
                        actual[ident - 17] = (now, int.from_bytes(data[1:3], 'big') * 25 / 65535 - 12.5, data[0] >> 4)
                    elif 1 <= ident <= 7 and size == 8 and data[:7] != b'\xff' * 7:
                        command[ident - 1] = (now, int.from_bytes(data[:2], 'big') * 25 / 65535 - 12.5)
                    else:
                        continue
                output.write(json.dumps({'t': now, 'phase': phase[0], 'id': ident, 'data': data.hex()}) + '\n')

    def sample():
        with lock:
            now = time.monotonic()
            assert len(actual) == len(command) == 7, 'Missing feedback'
            assert all(now - actual[i][0] < .2 and actual[i][2] == 1 for i in range(7)), 'Feedback lost/disabled'
            assert all(now - command[i][0] < .2 for i in range(7)), 'Command feedback lost'
            q = np.array([actual[i][1] for i in range(7)])
            c = np.array([command[i][1] for i in range(7)])
            assert np.all(q >= lower) and np.all(q <= upper), 'Actual outside reviewed envelope'
            assert np.max(abs(q[others] - origin[others])) < .01, 'Other joints moved unexpectedly'
            assert np.all(c >= command_low) and np.all(c <= command_high), 'Unexpected reference'
            assert np.max(abs(c[others] - initial[others])) < .0004, 'Other support references changed'
            trace.append({'t': now, 'phase': phase[0], 'actual_rad': q.tolist(), 'command_rad': c.tolist()})
            return q, c

    def observe(label, seconds, target=None):
        phase[0] = label
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            sample()
            if target is None:
                rclpy.spin_once(node, timeout_sec=0)
                time.sleep(.02)
            else:
                node._publish_target(target.tolist(), .02)

    thread = threading.Thread(target=read, daemon=True)
    thread.start()
    try:
        time.sleep(.3)
        q, c = sample()
        assert np.max(abs(q - origin)) < .003, 'Initial actual changed'
        assert np.max(abs(c - initial)) < .0004, 'Initial command changed'
        assert node.count_publishers('/right_forward_position_controller/commands') == 1
        scene = node.create_client(GetPlanningScene, '/get_planning_scene')
        validity = node.create_client(GetStateValidity, '/check_state_validity')
        assert scene.wait_for_service(timeout_sec=5) and validity.wait_for_service(timeout_sec=5)

        def wait(future):
            rclpy.spin_until_future_complete(node, future, timeout_sec=5)
            assert future.done() and future.result() is not None, 'Model check timeout'
            return future.result()

        req = GetPlanningScene.Request()
        req.components.components = 2
        state = wait(scene.call_async(req)).scene.robot_state
        checks = 0
        for origin_state in (initial, origin):
            previous = origin_state.copy()
            for target in targets:
                endpoint = origin_state.copy()
                endpoint[5] = target[5]
                for f in np.linspace(0, 1, 61):
                    values = previous + f * (endpoint - previous)
                    assert kin.within_limits(values, .02)
                    req = GetStateValidity.Request()
                    req.robot_state = copy.deepcopy(state)
                    req.robot_state.is_diff = False
                    req.group_name = 'right_arm'
                    for name, value in zip(kin.joint_names, values):
                        req.robot_state.joint_state.position[state.joint_state.name.index(name)] = float(value)
                    assert wait(validity.call_async(req)).valid, 'Model collision'
                    checks += 1
                previous = endpoint
        result['model_checks_passed'] = checks
        observe('baseline', 5)
        baseline = np.array([r['actual_rad'] for r in trace if r['phase'] == 'baseline'])
        assert np.max(np.ptp(baseline, axis=0)) < .003, 'Baseline moving'
        previous = initial
        labels = ('establish_reference', 'positive') if (args.positive_comparison or args.load_comparison) else ('negative', 'positive')
        stages = [('positive', targets[1])] if args.positive_step_only else list(zip(labels, targets))
        for label, target in stages:
            before = sample()[0]
            if label != 'establish_reference':
                assert (target[5] - before[5]) * (-1 if label == 'negative' else 1) > .005, 'Intended position error sign not established'
            if label == 'positive' and (args.positive_comparison or args.positive_step_only or args.load_comparison):
                result['positive_start_difference_from_baseline_rad'] = float(before[5] - baseline_endpoint)
                result['positive_start_matched_within_0p003rad'] = bool(abs(before[5] - baseline_endpoint) < .003)
                if args.positive_comparison:
                    assert result['positive_start_matched_within_0p003rad'], 'Positive comparison start not matched; do not continue'
            phase[0] = label + '_move'
            for f in np.linspace(0, 1, 151):
                sample()
                smooth = 10*f**3 - 15*f**4 + 6*f**5
                result['motion_sent'] = True
                node._publish_target((previous + smooth * (target - previous)).tolist(), .02)
            observe(label + '_hold', 10, target)
            rows = [r for r in trace if r['phase'] == label + '_hold']
            tail = np.array([r['actual_rad'] for r in rows if r['t'] >= rows[-1]['t'] - 2])
            assert np.max(np.ptp(tail, axis=0)) < .003, 'Endpoint not stable; no next stage'
            delta = tail.mean(axis=0)[5] - before[5]
            if label != 'establish_reference':
                assert delta * (-1 if label == 'negative' else 1) >= -.002, 'Wrong-direction response; no next stage'
            previous = target
        node.destroy_publisher(node.publisher)
        observe('after_publisher_exit', 10)
        result['completed'] = True
    except Exception as error:
        result['fault'] = str(error)
    finally:
        stop.set()
        thread.join(1)
        sock.close()
        node.destroy_node()
        rclpy.shutdown()
        result['samples'] = trace
        (folder / 'result.json').write_text(json.dumps(result, indent=2))
        print(json.dumps({k: v for k, v in result.items() if k != 'samples'}), flush=True)


if __name__ == '__main__':
    main()
