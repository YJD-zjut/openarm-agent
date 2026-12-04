"""One guarded X+ step and bounded recovery on forward-settle timeout."""
import argparse
import csv
import json
import signal
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import yaml

from j4_terminal_test import nominal_bin_centres, position_codes
from prepare_fixed_pose_reference import ROOT, SerialChainKinematics
from run_right_pose6d_steps import capture


def load_motion(folder):
    with (folder / 'motion.csv').open() as stream:
        return list(csv.DictReader(stream))


def feedback_and_wire(folder):
    guard = json.loads((folder / 'guard/outcome.json').read_text())
    if guard['fault'] is not None:
        raise RuntimeError(f"Independent monitor fault: {guard['fault']}")
    latest = guard['final_snapshot']['latest']
    return [latest[f'command_{j}'][1]['q'] for j in range(1, 8)]


def recover(folder, predicted, target, model, binary, allow_half):
    folder.mkdir()
    actual, wire = capture(folder / 'anchor_receiver', predicted)
    start = nominal_bin_centres(np.array(wire))
    goal = nominal_bin_centres(np.array(target))
    fraction = 1.
    if np.max(abs(goal - actual)) >= .06 and allow_half:
        fraction = .5
        goal = (position_codes((start + goal) / 2) + .5) * 25 / 65535 - 12.5
    t = np.linspace(0, 22, 1101)
    u = np.clip((t - 2) / 8, 0, 1)
    q = start + (u**3 * (10 + u * (-15 + 6*u)))[:, None] * (goal-start)
    velocity = np.gradient(q, .02, axis=0)
    if (np.any(q < model.lower_bounds) or np.any(q > model.upper_bounds)
            or np.max(abs(q-actual)) >= .06 or np.max(abs(velocity)) >= .02
            or np.max(abs(np.gradient(velocity, .02, axis=0))) >= .02
            or not np.array_equal(position_codes(start), position_codes(wire))):
        raise RuntimeError('Recovery reference failed the joint, speed or tracking preflight')
    ref = folder / 'reference.csv'
    np.savetxt(ref, np.c_[t, q], delimiter=',', header='time_s,q1,q2,q3,q4,q5,q6,q7', comments='')
    config = dict(side='right', mode='open', execute=False, hold_seconds=0.,
                  reference_csv=str(ref), log=str(folder/'motion.csv'),
                  expected_initial_actual=actual.tolist(), expected_retained_reference=wire)
    bound = folder / 'bound.yaml'
    bound.write_text(yaml.safe_dump({'cartesian_position_outer_loop': {'ros__parameters': config}}))
    with (folder/'guard.log').open('w') as guard_log, (folder/'motion.log').open('w') as motion_log:
        guard = subprocess.Popen([sys.executable, str(ROOT/'scripts/cartesian_outer_passive_guard.py'),
                                  '--side', 'right', '--output', str(folder/'guard')],
                                 stdout=guard_log, stderr=subprocess.STDOUT)
        try:
            time.sleep(2)
            if guard.poll() is not None or (folder/'guard/critical_events.jsonl').stat().st_size:
                raise RuntimeError('Recovery guard not ready')
            subprocess.run([str(binary), '--ros-args', '--params-file', str(bound), '-p', 'execute:=true'],
                           stdout=motion_log, stderr=subprocess.STDOUT, check=True, timeout=35)
            time.sleep(3)
        finally:
            if guard.poll() is None:
                guard.send_signal(signal.SIGINT)
                guard.wait(timeout=25)
    if float(load_motion(folder)[-1]['elapsed_s']) < 21.9:
        raise RuntimeError('Recovery trajectory incomplete')
    wire = feedback_and_wire(folder)
    if not np.array_equal(position_codes(wire), position_codes(goal)):
        raise RuntimeError('Recovery did not retain the planned final CAN code')
    return wire, fraction


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--previous', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--binary', type=Path, required=True)
    args = parser.parse_args()
    root = args.output.resolve()
    root.mkdir()
    binary = args.binary.resolve(strict=True)
    report = dict(forward_settled=False, recovery_completed=False)
    try:
        subprocess.run([sys.executable, str(ROOT/'scripts/run_right_pose6d_steps.py'),
                        '--single', 'x_plus', '--motion-seconds', '5', '--require-forward-settle',
                        '--resume-restored-start', '--previous', str(args.previous),
                        '--output', str(root/'step'), '--binary', str(binary)], check=True)
        item = json.loads((root/'step/summary.json').read_text())[0]
        report['step'] = item
        if item['status'] in ('complete', 'outside_stage_targets'):
            report.update(forward_settled=True, return_completed=True, return_residual_mm=item['return_mm'],
                          forward_peak_z_mm=item['forward_peak_z_mm'])
            return
        if item['status'] != 'forward_settle_timeout':
            raise RuntimeError('Step stopped before a verified settle timeout')
        step = root/'step/x_plus_1'
        rows = load_motion(step)
        if not 12.9 <= float(rows[-1]['elapsed_s']) < 13:
            raise RuntimeError('Timeout log is outside the expected return boundary')
        wire = feedback_and_wire(step)
        published = [float(rows[-1][f'q_published{j}']) for j in range(1, 8)]
        if not np.array_equal(position_codes(published), position_codes(wire)):
            raise RuntimeError('Last command does not match the timeout CAN capture')
        target = yaml.safe_load((step/'bound.yaml').read_text())[
            'cartesian_position_outer_loop']['ros__parameters']['expected_retained_reference']
        model = SerialChainKinematics.from_urdf_file(ROOT/'generated/v10_bimanual_stock_gravity.urdf','right')
        xyz = [f'p{axis}_actual' for axis in 'xyz']
        start = np.mean([[float(row[key]) for key in xyz] for row in rows
                         if 1 <= float(row['elapsed_s']) < 2], axis=0)
        report['forward_peak_z_mm'] = float(max(abs(float(row['pz_actual'])-start[2])
                                                 for row in rows if float(row['elapsed_s']) >= 2) * 1000)
        folder = root/'recovery_1'
        wire, fraction = recover(folder, wire, target, model, binary, allow_half=True)
        if fraction < 1:
            folder = root/'recovery_2'
            wire, _ = recover(folder, wire, target, model, binary, allow_half=False)
        actual, _ = capture(root/'final_hold', wire)
        report.update(recovery_completed=True, return_completed=True,
                      return_residual_mm=float(np.linalg.norm(model.forward(actual)[:3,3] - start)*1000))
    except (RuntimeError, ValueError, OSError, subprocess.SubprocessError) as error:
        report['error'] = str(error)
    finally:
        (root/'summary.json').write_text(json.dumps(report,indent=2)+'\n')
        print(json.dumps(report,indent=2),flush=True)
    if 'error' in report:
        sys.exit(1)


if __name__ == '__main__':
    main()
