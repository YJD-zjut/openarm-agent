#!/usr/bin/env python3
"""Execute only screened segment 1; retained reference is not an emergency stop."""
import argparse
import hashlib
import json
import socket
import struct
import threading
import time
from pathlib import Path

import rclpy
from rclpy.node import Node
from std_msgs.msg import Float64MultiArray

from first_segment_interruption_math import full_segment_target
from position_code_math import intended_position_code, stable_position_command
from run_stage3_observation_restore_once import sample_spatial_path

ROOT = Path(__file__).resolve().parents[1]
SCREEN = ROOT / 'logs/fixed_baseline_reentry_screen_20261102_v3.json'
MANIFEST = ROOT / 'generated/stage3_right_j1_kp80_20261029/staging/manifest.json'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--execute', action='store_true')
    parser.add_argument('--deployment-manifest', type=Path, default=MANIFEST)
    parser.add_argument('--air-x20', action='store_true', help='Run only the freshly screened 8-second air X+20 reference path')
    parser.add_argument('--air-x10', action='store_true', help='Run only one freshly screened 8-second air X+10 reference path')
    parser.add_argument('--air-x20-repeat', action='store_true', help='Same fixed X+20 path from a matched actual start')
    parser.add_argument('--air-x20-return', action='store_true', help='Return along the exact reverse reference waypoints')
    parser.add_argument('--return-distance-mm', type=int, choices=(10, 20), default=20)
    parser.add_argument('--return-low', action='store_true', help='One screened 12-second return to the original low reference')
    parser.add_argument('--repeat-mid', action='store_true', help='One low-to-mid repeat; not a matched-state X baseline')
    parser.add_argument('--screen-path', type=Path, help='Fresh read-only screen for the selected path')
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if not args.execute or args.output.exists():
        parser.error('Explicit --execute and a new output file are required')
    if sum((args.air_x20, args.air_x10, args.air_x20_repeat, args.air_x20_return, args.return_low, args.repeat_mid)) > 1:
        parser.error('Select only one path')
    if (args.air_x20_repeat or args.air_x10) and args.screen_path is None:
        parser.error('--air-x20-repeat and --air-x10 require --screen-path')
    screen_path = (args.screen_path.resolve() if args.screen_path is not None else
                   ROOT / 'logs/fixed_repeat_mid_screen_20261102.json' if args.repeat_mid else
                   ROOT / 'logs/fixed_air_to_low_screen_20261102.json' if args.return_low else
                   ROOT / 'logs/fixed_air_x20_return_screen_20261102.json' if args.air_x20_return else
                   ROOT / 'logs/fixed_air_x20_plan_20261102_v2.json' if args.air_x20 else SCREEN)
    plan = json.loads(screen_path.read_text())
    allowed_manifests = {MANIFEST.resolve(), (ROOT / 'generated/stage3_vmax10_left_readonly_20261029/staging/manifest.json').resolve()}
    assert args.deployment_manifest.resolve() in allowed_manifests, 'Unreviewed deployment'
    manifest = json.loads(args.deployment_manifest.read_text())
    library = Path(manifest['library'])
    assert hashlib.sha256(library.read_bytes()).hexdigest() == manifest['library_sha256']
    loaded = []
    for maps in Path('/proc').glob('[0-9]*/maps'):
        try:
            if str(library) in maps.read_text():
                loaded.append(maps.parent.name)
        except (PermissionError, FileNotFoundError, ProcessLookupError):
            pass
    assert len(loaded) == 1, 'Reviewed library not uniquely loaded'
    assert not plan['execution_allowed'] and plan['gravity_no_clipping_predicted']
    if args.return_low or args.repeat_mid:
        assert plan['offline_only'] and plan['model_checks'] == 242 and not plan['model_invalid']
        assert plan['duration_sec'] == 12
        assert plan['mode'] == ('repeat_mid' if args.repeat_mid else 'return_low')
        assert all(len(plan[key]) == 7 for key in ('start_rad', 'target_rad'))
        duration = 12
    elif args.air_x20_return:
        assert plan['offline_only'] and plan['model_checks'] == 2 * (args.return_distance_mm + 1) and not plan['model_invalid']
        assert plan['duration_sec'] == 8 and len(plan['waypoints_rad']) == args.return_distance_mm + 1
        source = Path(plan['source_plan'])
        assert hashlib.sha256(source.read_bytes()).hexdigest() == plan['source_plan_sha256']
        forward_plan = json.loads(source.read_text())
        assert forward_plan['requested_reference_dx_mm'] == args.return_distance_mm
        assert plan['waypoints_rad'][1:] == forward_plan['waypoints_rad'][::-1][1:], 'Reverse path changed'
        assert max(abs(a-b) for a,b in zip(plan['waypoints_rad'][0], forward_plan['waypoints_rad'][-1])) <= .0004
        assert abs(plan['reference_model_delta_mm'][0]+args.return_distance_mm) < .1
        assert abs(plan['reference_model_delta_mm'][1]) < .2 and abs(plan['reference_model_delta_mm'][2]) < (.3 if args.return_distance_mm == 10 else .2)
        waypoints = plan['waypoints_rad']
        assert max(abs(b-a) for left,right in zip(waypoints,waypoints[1:]) for a,b in zip(left,right)) <= .012
        duration = 8
    elif args.air_x20 or args.air_x10 or args.air_x20_repeat:
        assert plan['offline_only'] and not plan['model_invalid']
        requested = 10 if args.air_x10 else 20
        assert plan['model_checks'] == (22 if args.air_x10 else 42)
        assert plan['requested_reference_dx_mm'] == requested and len(plan['waypoints_rad']) == requested + 1
        assert abs(plan['reference_model_delta_mm'][0]-requested) < .1
        assert abs(plan['reference_model_delta_mm'][1]) < .2 and abs(plan['reference_model_delta_mm'][2]) < .2
        assert plan['reference_model_orientation_error_deg'] < .15
        waypoints = plan['waypoints_rad']
        first = json.loads((ROOT / 'logs/fixed_air_x20_plan_20261102_v2.json').read_text())
        if args.air_x10:
            assert max(abs(a-b) for a,b in zip(plan['right']['command_rad'], first['right']['command_rad'])) <= .001, 'Air start reference changed'
        else:
            assert waypoints == first['waypoints_rad'], 'Fixed reference path changed'
            if plan.get('frozen_source'):
                frozen_source = Path(plan['frozen_source'])
                assert hashlib.sha256(frozen_source.read_bytes()).hexdigest() == plan['frozen_source_sha256']
                assert json.loads(frozen_source.read_text())['waypoints_rad'] == waypoints
                assert max(abs(a-b) for a,b in zip(plan['right']['command_rad'],waypoints[0])) <= .0004, 'Frozen first command discontinuity'
            else:
                assert plan['right']['command_rad'] == first['right']['command_rad'], 'Fixed reference start changed'
        if args.air_x20_repeat:
            assert max(abs(a-b) for a,b in zip(plan['right']['actual_rad'],first['right']['actual_rad'])) <= .003, 'Actual start not comparable'
        assert max(abs(b-a) for left,right in zip(waypoints,waypoints[1:]) for a,b in zip(left,right)) <= .012
        duration = 8
    else:
        assert plan['offline_screen_only'] and plan['model_checks'] == 484 and plan['invalid_count'] == 0
        assert plan['durations_sec'] == [12, 14] and len(plan['targets_rad']) == 2
        duration = 12
    assert time.time() - screen_path.stat().st_mtime < 120, 'Screen expired; refresh before motion'
    start = plan['right']['command_rad']
    actual_start = plan['right']['actual_rad']
    endpoint = plan['target_rad'] if args.return_low or args.repeat_mid else waypoints[-1] if args.air_x20 or args.air_x10 or args.air_x20_repeat or args.air_x20_return else plan['targets_rad'][0]
    left_start = plan['left']['actual_rad']
    assert all(len(x) == 7 for x in (start, actual_start, endpoint, left_start))
    lock, stop = threading.Lock(), threading.Event()
    state = {'left': {}, 'right': {}, 'commands': {}, 'left_commands': 0, 'gripper_commands': 0}
    rows = []
    phase = ['preflight']

    def listen(interface):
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
                data = packet[8:8+size]
                now = time.monotonic()
                if size != 8:
                    continue
                with lock:
                    if 17 <= ident <= 23 and data[0] & 15 == ident - 16:
                        side = 'left' if interface == 'can1' else 'right'
                        state[side][ident-16] = (now, data[0] >> 4, int.from_bytes(data[1:3], 'big')*25/65535-12.5)
                    elif 1 <= ident <= 7 and data[:7] != b'\xff'*7:
                        if interface == 'can1':
                            state['left_commands'] += 1
                        else:
                            state['commands'][ident] = (now, int.from_bytes(data[:2], 'big')*25/65535-12.5)
                    elif ident == 8 and interface == 'can0' and data[:7] != b'\xff'*7:
                        state['gripper_commands'] += 1  # Existing gripper hold is allowed; no change is requested here.
                    else:
                        continue
                    rows.append({'t': now, 'phase': phase[0], 'bus': interface, 'id': ident, 'data': data.hex()})

    threads = [threading.Thread(target=listen, args=(interface,), daemon=True) for interface in ('can0', 'can1')]
    for thread in threads:
        thread.start()
    rclpy.init()
    node = Node('fixed_air_x10_once' if args.air_x10 else 'fixed_air_x20_repeat_once' if args.air_x20_repeat else 'fixed_repeat_mid_once' if args.repeat_mid else 'fixed_air_to_low_once' if args.return_low else 'fixed_air_x20_return_once' if args.air_x20_return else 'fixed_air_x20_once' if args.air_x20 else 'fixed_baseline_reentry_segment1')
    publisher = node.create_publisher(Float64MultiArray, '/right_forward_position_controller/commands', 10)
    result = {'completed': False, 'fault': None, 'segment': 'air_x10' if args.air_x10 else 'air_x20_repeat' if args.air_x20_repeat else 'repeat_mid' if args.repeat_mid else 'return_low' if args.return_low else 'air_x20_return' if args.air_x20_return else 'air_x20' if args.air_x20 else 1, 'duration_sec': duration,
              'screen_path': str(screen_path),
              'stop_semantics': 'Publisher stops; driver retains last reference. This is not an emergency stop.'}

    def check():
        with lock:
            now = time.monotonic()
            if state['left_commands']:
                raise RuntimeError('Unexpected left command')
            if len(state['left']) != 7 or len(state['right']) != 7 or len(state['commands']) != 7:
                raise RuntimeError('Incomplete joint feedback')
            if any(now-state['left'][j][0] > .2 or state['left'][j][1] != 0 or
                   abs(state['left'][j][2]-left_start[j-1]) > .02 for j in range(1,8)):
                raise RuntimeError('Left state changed or stale')
            if any(now-state['right'][j][0] > .2 or state['right'][j][1] != 1 or
                   now-state['commands'][j][0] > .2 for j in range(1,8)):
                raise RuntimeError('Right feedback/reference stale or disabled')
            actual = [state['right'][j][2] for j in range(1,8)]
            command = [state['commands'][j][1] for j in range(1,8)]
            if max(abs(a-b) for a,b in zip(actual, command)) > .06:
                raise RuntimeError('Right tracking deviation above 0.06 rad')
            return actual, command

    try:
        time.sleep(.5)
        assert node.count_subscribers('/right_forward_position_controller/commands') == 1
        assert node.count_publishers('/right_forward_position_controller/commands') == 1
        actual, command = check()
        assert max(abs(a-b) for a,b in zip(actual, actual_start)) < .003, 'Screened actual start changed'
        assert max(abs(a-b) for a,b in zip(command, start)) < .0004, 'Screened reference start changed'
        phase[0] = 'motion'
        began = time.monotonic()
        while True:
            elapsed = time.monotonic()-began
            if elapsed >= duration:
                break
            check()
            message = Float64MultiArray()
            if args.air_x20 or args.air_x10 or args.air_x20_repeat or args.air_x20_return:
                f = elapsed/duration
                smooth = 10*f**3-15*f**4+6*f**5
                message.data = sample_spatial_path(waypoints, smooth).tolist()
            else:
                message.data = full_segment_target(start, endpoint, elapsed)
            message.data = [stable_position_command(value) for value in message.data]
            publisher.publish(message)
            rclpy.spin_once(node, timeout_sec=0)
            time.sleep(.02)
        check()
        final_message = Float64MultiArray()
        final_message.data = [stable_position_command(float(value)) for value in endpoint]
        publisher.publish(final_message)
        rclpy.spin_once(node, timeout_sec=0)
        time.sleep(.05)
        check()
        expected_codes = [intended_position_code(float(value)) for value in endpoint]
        deadline = time.monotonic() + .3
        while True:
            _, observed = check()
            if [intended_position_code(value) for value in observed] == expected_codes:
                result['endpoint_can_codes_confirmed'] = expected_codes
                break
            if time.monotonic() >= deadline:
                raise RuntimeError('Final CAN position codes not confirmed')
            time.sleep(.01)
        node.destroy_publisher(publisher)
        phase[0] = 'post_publish'
        until = time.monotonic()+10.2
        while time.monotonic()<until:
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
        with args.output.open('x') as output:
            json.dump(result, output)
        print(json.dumps({k:v for k,v in result.items() if k != 'rows'}, indent=2))
    return 0 if result['completed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
