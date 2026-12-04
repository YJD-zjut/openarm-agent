"""Prepare a repeat of the reviewed X+10mm command path without transmitting CAN."""
import copy
import argparse
import hashlib
import json
from pathlib import Path
import socket
import struct
import time

import numpy as np

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--current-reference', type=Path)
    profiles = parser.add_mutually_exclusive_group()
    profiles.add_argument('--gravity-candidate', action='store_true')
    profiles.add_argument('--j4-kp5808', action='store_true')
    args = parser.parse_args()
    gravity_mode = args.gravity_candidate or args.j4_kp5808
    assert gravity_mode or args.current_reference is not None
    folder = ROOT / ('logs/j4kp5808_x10mm_20261027' if args.j4_kp5808 else 'logs/gravity_x10mm_20261027' if args.gravity_candidate else 'logs/x10mm_observation_repeat_20261027')
    assert not folder.exists(), 'Single preparation only'
    manifest_path = ROOT / ('generated/stage3_gravity_j4_kp5808_20261027/staging/manifest.json' if args.j4_kp5808 else 'generated/stage3_gravity_only_20261027/staging/manifest.json' if args.gravity_candidate else 'generated/stage3_kp_j6_1452_20261026/staging/manifest.json')
    manifest = json.loads(manifest_path.read_text())
    library = Path(manifest['library'])
    assert hashlib.sha256(library.read_bytes()).hexdigest() == manifest['library_sha256']
    pid = 14792 if args.j4_kp5808 else 12830 if args.gravity_candidate else 9043
    assert str(library) in Path(f'/proc/{pid}/maps').read_text()
    sender = ROOT / 'generated/stage3_recovery_20261023/evidence/send_joint_target_retained.py'
    assert hashlib.sha256(sender.read_bytes()).hexdigest() == 'd168561b1ceb11f43bc1d52f4a00fe8bb93cc8f30f1a2cef58dd759895859c39'
    actual, command, rows = {}, {}, []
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
                assert data[0] >> 4 == 1
                actual[ident - 17] = (now, int.from_bytes(data[1:3], 'big') * 25 / 65535 - 12.5)
            elif 1 <= ident <= 7 and data[:7] != b'\xff' * 7:
                command[ident - 1] = (now, int.from_bytes(data[:2], 'big') * 25 / 65535 - 12.5)
            if len(actual) == len(command) == 7:
                assert all(now - x[0] < .2 for x in [*actual.values(), *command.values()])
                rows.append({'t': now, 'actual': [actual[i][1] for i in range(7)],
                             'command': [command[i][1] for i in range(7)]})
    assert rows and rows[-1]['t'] - rows[0]['t'] > 4
    assert np.max(np.ptp([r['actual'] for r in rows], axis=0)) < .003
    assert np.max(np.ptp([r['command'] for r in rows], axis=0)) < .0004
    baseline = ROOT / 'logs/x10mm_kp_all110_stable_20261026/plan.json'
    plan = copy.deepcopy(json.loads(baseline.read_text()))
    assert np.max(abs(np.array(rows[-1]['command']) - plan['command_start_rad'])) < .0004
    previous_path = ROOT / ('logs/j4kp5808_observation_reentry_20261027/execution.json' if args.j4_kp5808 else 'logs/gravity_observation_reentry_20261027/execution.json' if args.gravity_candidate else 'logs/observation_reentry_20261027/execution.json')
    previous = json.loads(previous_path.read_text())
    assert previous['completed'] and previous['fault'] is None
    if gravity_mode:
        assert np.max(abs(np.array(rows[-1]['actual']) - previous['samples'][-1]['actual_rad'])) < .003
        assert np.max(abs(np.array(rows[-1]['command']) - previous['samples'][-1]['command_rad'])) < .0004
    else:
        current = json.loads(args.current_reference.read_text())
        assert not current['motion_sent']
        assert max(current['span_deg']) < np.degrees(.003)
        assert np.max(abs(np.array(rows[-1]['actual']) - current['actual_rad'])) < .003
        assert np.max(abs(np.array(rows[-1]['command']) - current['command_rad'])) < .0004
    plan.update(actual_start_rad=rows[-1]['actual'], baseline_trial=str(baseline.parent),
                gain_profile=manifest['archived_gains'], encoded_kp=None,
                deployment_manifest=str(manifest_path),
                driver_pid=pid, same_waypoints_as_baseline=True,
                previous_guarded_attempt=None, retry_after_measured_stability=False,
                left_actual_rad=json.loads((ROOT / 'logs/j6_low_load_precheck_20261027_01.json').read_text())['buses']['can1']['joints_rad'],
                left_state_source='Earlier same-session disabled snapshot; left remains unconfigured',
                semantics='Direct IK waypoints of retained command FK + base X 10mm; fixed command orientation; actual feedback is measured separately, not reset into command.',
                strict_same_actual_start_comparison=False)
    plan['current_feedback_reference'] = str(previous_path if gravity_mode else args.current_reference)
    plan['actual_change_since_observation_endpoint_rad'] = (np.array(rows[-1]['actual']) - previous['samples'][-1]['actual_rad']).tolist()
    if gravity_mode:
        import sys
        sys.path.insert(0, str(ROOT / 'src'))
        import PyKDL as kdl
        from calibration.homing_hardware import make_gravity_chain
        chain = make_gravity_chain(Path(manifest['gravity_model']))
        solver = kdl.ChainDynParam(chain, kdl.Vector(0, 0, -9.81))
        torques = []
        waypoints = np.array(plan['waypoints_rad'])
        for origin in (np.array(rows[-1]['actual']), np.array(plan['command_start_rad'])):
            for a, b in zip(waypoints, waypoints[1:]):
                for f in np.linspace(0, 1, 31):
                    values = origin + a - waypoints[0] + f * (b - a)
                    q, g = kdl.JntArray(7), kdl.JntArray(7)
                    for i, value in enumerate(values): q[i] = float(value)
                    assert solver.JntToGravity(q, g) >= 0
                    torques.append([g[i] * .75 for i in range(7)])
        peak = np.max(abs(np.array(torques)), axis=0)
        assert np.all(peak < np.array([6., 6., 3.5, 3.5, 2., 1.5, 1.5]))
        plan['gravity_requested_peak_abs_nm'] = peak.tolist()
        left_file = ROOT / ('logs/gravity_j4_kp5808_prestart_20261027_01.json' if args.j4_kp5808 else 'logs/gravity_queue32_verified_20261027_01.json')
        plan['left_actual_rad'] = json.loads(left_file.read_text())['buses']['can1']['joints_rad']
    folder.mkdir()
    (folder / 'preflight.json').write_text(json.dumps(rows, indent=2))
    (folder / 'plan.json').write_text(json.dumps(plan, indent=2))
    print(json.dumps({'directory': str(folder), 'actual_start_rad': plan['actual_start_rad'],
                      'command_start_rad': plan['command_start_rad'],
                      'waypoints': len(plan['waypoints_rad']), 'gain_profile': plan['gain_profile']}, indent=2))


if __name__ == '__main__':
    main()
