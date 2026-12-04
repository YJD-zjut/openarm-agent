"""One camera-free X response measurement; no compensation or automatic return."""
import copy
import argparse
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
    parser.add_argument('--directory', type=Path, default=ROOT / 'logs/x_probe_20261026_153121')
    parser.add_argument('--distance-mm', type=int, choices=(2, 10), default=2)
    parser.add_argument('--direction', type=int, choices=(-1, 1), default=1)
    args = parser.parse_args()
    directory = args.directory
    plan = json.loads((directory / 'plan.json').read_text())
    assert not (directory / 'result.json').exists(), 'Single test only'
    start, target = (np.array(plan[key]) for key in ('command_start_rad', 'target_rad'))
    waypoints = np.array(plan.get('waypoints_rad', [start.tolist(), target.tolist()]))
    assert np.max(abs(waypoints[0] - start)) < 1e-12
    assert np.max(abs(waypoints[-1] - target)) < 1e-12
    assert np.max(abs(np.diff(waypoints, axis=0))) <= .012
    kin = SerialChainKinematics.from_urdf_file(ROOT / 'generated/v10_bimanual_stock_gravity.urdf', 'right')
    assert np.linalg.norm(kin.forward(target)[:3, 3] - kin.forward(start)[:3, 3] - [args.direction * args.distance_mm / 1000, 0, 0]) < .00001
    for point in waypoints:
        pose = kin.forward(point)
        origin = kin.forward(start)
        from scipy.spatial.transform import Rotation
        assert abs(pose[1, 3] - origin[1, 3]) < .00015
        assert abs(pose[2, 3] - origin[2, 3]) < .00015
        assert Rotation.from_matrix(origin[:3, :3].T @ pose[:3, :3]).magnitude() < np.deg2rad(.15)
    spec = importlib.util.spec_from_file_location('retained', ROOT / 'generated/stage3_recovery_20261023/evidence/send_joint_target_retained.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    rclpy.init()
    node = module.JointTargetSender('right', target.tolist(), 50, 3 * (len(waypoints) - 1), 10)
    sock = socket.socket(socket.PF_CAN, socket.SOCK_RAW, socket.CAN_RAW)
    sock.setsockopt(socket.SOL_CAN_RAW, socket.CAN_RAW_FD_FRAMES, 1)
    sock.bind(('can0',))
    sock.settimeout(.1)
    latest, command, trace = {}, {}, []
    lock = threading.Lock()
    stopped = threading.Event()
    phase = ['preflight']
    report = {'motion_sent': False, 'completed': False, 'fault': None,
              'requested_signed_x_mm': args.direction * args.distance_mm,
              'exit_behavior': 'Retain last driver reference; no disable, target reset or reverse motion',
              'semantics': plan['semantics']}

    def read():
        with (directory / 'can.jsonl').open('x') as output:
            while not stopped.is_set():
                try:
                    packet = sock.recv(72)
                except socket.timeout:
                    continue
                ident, size = struct.unpack_from('=IB', packet)
                data = packet[8:8 + size]
                now = time.monotonic()
                with lock:
                    if 17 <= ident <= 23 and size == 8:
                        latest[ident - 17] = (now, int.from_bytes(data[1:3], 'big') * 25 / 65535 - 12.5, data[0] >> 4)
                    elif 1 <= ident <= 7 and size == 8 and data[:7] != b'\xff' * 7:
                        command[ident - 1] = (now, int.from_bytes(data[:2], 'big') * 25 / 65535 - 12.5)
                    else:
                        continue
                output.write(json.dumps({'t': now, 'phase': phase[0], 'id': ident, 'data': data.hex()}) + '\n')

    def sample():
        with lock:
            now = time.monotonic()
            assert len(latest) == len(command) == 7
            assert all(now - latest[i][0] < .2 and latest[i][2] == 1 for i in range(7)), 'Feedback lost/disabled'
            assert all(now - command[i][0] < .2 for i in range(7)), 'Command feedback stale'
            q = np.array([latest[i][1] for i in range(7)])
            c = np.array([command[i][1] for i in range(7)])
            assert np.all(c >= np.minimum(start, target) - .001) and np.all(c <= np.maximum(start, target) + .001), 'Unexpected reference'
            displacement = q - np.array(plan['actual_start_rad'])
            delta = target - start
            assert np.all(displacement >= np.minimum(delta, 0) - .03) and np.all(displacement <= np.maximum(delta, 0) + .03), 'Actual leaves test envelope'
            trace.append({'t': now, 'phase': phase[0], 'actual_rad': q.tolist(), 'command_rad': c.tolist(),
                          'model_xyz_m': kin.forward(q)[:3, 3].tolist()})

    def wait(seconds):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            sample()
            rclpy.spin_once(node, timeout_sec=0)
            time.sleep(.02)

    thread = threading.Thread(target=read, daemon=True)
    thread.start()
    try:
        time.sleep(.3)
        sample()
        assert node.count_publishers('/right_forward_position_controller/commands') == 1
        scene_client = node.create_client(GetPlanningScene, '/get_planning_scene')
        validity = node.create_client(GetStateValidity, '/check_state_validity')
        assert scene_client.wait_for_service(timeout_sec=5) and validity.wait_for_service(timeout_sec=5)
        request = GetPlanningScene.Request()
        request.components.components = 2 | 16
        future = scene_client.call_async(request)
        rclpy.spin_until_future_complete(node, future, timeout_sec=5)
        assert future.done() and future.result() is not None
        state = future.result().scene.robot_state
        if 'left_actual_rad' in plan:
            assert len(plan['left_actual_rad']) == 7
            for i, value in enumerate(plan['left_actual_rad'], 1):
                name = f'openarm_left_joint{i}'
                state.joint_state.position[state.joint_state.name.index(name)] = float(value)
        for origin in (start, np.array(plan['actual_start_rad'])):
            dense = []
            for left, right in zip(waypoints, waypoints[1:]):
                dense.extend(origin + left - start + fraction * (right - left) for fraction in np.linspace(0, 1, 31))
            for values in dense:
                assert kin.within_limits(values, .02)
                request = GetStateValidity.Request()
                request.robot_state = copy.deepcopy(state)
                request.robot_state.is_diff = False
                request.group_name = 'right_arm'
                for name, value in zip(kin.joint_names, values):
                    request.robot_state.joint_state.position[state.joint_state.name.index(name)] = float(value)
                future = validity.call_async(request)
                rclpy.spin_until_future_complete(node, future, timeout_sec=5)
                assert future.done() and future.result().valid, 'Model collision or timeout'
        phase[0] = 'baseline'
        wait(5)
        baseline = [x for x in trace if x['phase'] == 'baseline']
        xyz = np.array([x['model_xyz_m'] for x in baseline])
        report['baseline_model_xyz_span_mm'] = (np.ptp(xyz, axis=0) * 1000).tolist()
        assert np.linalg.norm(np.ptp(xyz, axis=0)) < .001, f'Baseline moving: cannot isolate {args.distance_mm}mm response'
        phase[0] = 'move'
        for left, right in zip(waypoints, waypoints[1:]):
            for f in np.linspace(0, 1, 151):
                sample()
                smooth = 10*f**3 - 15*f**4 + 6*f**5
                report['motion_sent'] = True
                node._publish_target((left + smooth * (right - left)).tolist(), .02)
        phase[0] = 'hold'
        end = time.monotonic() + 10
        while time.monotonic() < end:
            sample()
            node._publish_target(target.tolist(), .02)
        # Observe after the motion publisher is gone, while hardware retains support.
        node.destroy_publisher(node.publisher)
        phase[0] = 'after_publisher_exit'
        wait(10)
        report['completed'] = True
    except Exception as error:
        report['fault'] = str(error)
    finally:
        stopped.set()
        thread.join(1)
        sock.close()
        node.destroy_node()
        rclpy.shutdown()
        report['samples'] = trace
        (directory / 'result.json').write_text(json.dumps(report, indent=2))
        print(json.dumps({k: v for k, v in report.items() if k != 'samples'}), flush=True)


if __name__ == '__main__':
    main()
