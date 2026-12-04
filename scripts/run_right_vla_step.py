"""Execute bounded, feedback-paced X or Y actions with the right-arm pose controller."""
import argparse
import csv
import json
import signal
import subprocess
import sys
import time
from pathlib import Path

from scipy.spatial.transform import Rotation

import numpy as np
import yaml

from j4_terminal_test import position_codes
from prepare_fixed_pose_reference import ROOT, SerialChainKinematics, plan
from run_right_pose6d_steps import capture
from run_right_xplus_acceptance import feedback_and_wire


def read_rows(file):
    with file.open() as stream:
        return list(csv.DictReader(stream))


def vector(row, key):
    return np.array([float(row[f'{key}{j}']) for j in range(1, 8)])


def source_state(folder, restored):
    params = yaml.safe_load((folder/'bound.yaml').read_text())['cartesian_position_outer_loop']['ros__parameters']
    if params.get('side') != 'right' or params.get('task_space') != 'pose6d':
        raise RuntimeError('A right-arm 6D source log is required')
    row = read_rows(folder/'motion.csv')[0 if restored else -1]
    return params, [vector(row, key) for key in ('q_ref', 'correction', 'dq_filtered')]


def prepare(folder, model, params, state, actual, wire, goal_delta, *, motion_seconds=5., goal_rotation=None):
    nominal, correction, filtered = state
    seed = correction - params.get('velocity_damping_s', .06) * filtered
    if not np.array_equal(position_codes(nominal + seed), position_codes(wire)):
        raise RuntimeError('Previous control state differs from live CAN')
    anchor = model.forward(actual)[:3, 3]
    reference = plan(model, nominal, goal_delta / 1000, anchor=anchor, motion_seconds=motion_seconds,
                     goal_rotation=goal_rotation)
    reference = reference[reference[:, 0] <= motion_seconds + 8. + 1e-9]
    command = reference[:, 1:] + seed
    if (np.any(command < model.lower_bounds) or np.any(command > model.upper_bounds)
            or np.max(abs(command-actual)) >= .06):
        raise RuntimeError('Action failed the existing command envelope')
    ref = folder/'reference.csv'
    np.savetxt(ref, reference, delimiter=',', header='time_s,q1,q2,q3,q4,q5,q6,q7', comments='')
    config = dict(params, execute=False, mode='closed', hold_seconds=0.,
                  return_gate_s=-1., shared_clock_enabled=False, seed_first_command=True,
                  reference_csv=str(ref), log=str(folder/'motion.csv'),
                  expected_initial_actual=actual.tolist(), expected_retained_reference=wire,
                  initial_correction_rad=correction.tolist(), initial_filtered_velocity_rad_s=filtered.tolist())
    config.pop('freeze_correction_windows', None)
    bound = folder/'bound.yaml'
    bound.write_text(yaml.safe_dump({'cartesian_position_outer_loop': {'ros__parameters': config}}))
    return bound, anchor


def assess(rows, anchor, goal_delta, tolerance, *, duration=13., orientation_tol=5.):
    def col(key):
        return np.array([float(row[key]) for row in rows])
    t = col('elapsed_s')
    if t[-1] < duration - .1:
        raise RuntimeError('Action did not complete its feedback window')
    xyz = np.column_stack([col(f'p{axis}_actual') for axis in 'xyz'])
    relative = (xyz - anchor) * 1000
    error = np.linalg.norm(relative - goal_delta, axis=1)
    angle = np.degrees(col('orientation_rad'))
    tail = t >= t[-1] - .5
    motion = t >= 2
    mean = relative[tail].mean(axis=0)
    settled = (t[-1] - t[tail][0] >= .47 and error[tail].max() <= tolerance
               and angle[tail].max() <= orientation_tol
               and (not np.any(goal_delta) or mean @ goal_delta > 0)
               and np.linalg.norm(relative[tail]-relative[-1],axis=1).max() <= 1.)
    return dict(status='reached' if settled else 'timeout', actual_xyz_mm=mean.tolist(),
                endpoint_error_mm=float(np.linalg.norm(mean-goal_delta)),
                peak_z_mm=float(abs(relative[motion,2]).max()),
                peak_non_target_mm=float(np.linalg.norm(cross_track(relative[motion], goal_delta),axis=1).max()),
                pose_peak_deg=float(angle[motion].max()),
                endpoint_orientation_error_deg=float(angle[tail].max()), elapsed_s=float(t[-1]),
                tail_error_peak_mm=float(error[tail].max()))


def run_guarded(folder, bound, binary):
    with (folder/'guard.log').open('w') as guard_log, (folder/'motion.log').open('w') as motion_log:
        guard = subprocess.Popen([sys.executable, str(ROOT/'scripts/cartesian_outer_passive_guard.py'),
                                  '--side','right','--output',str(folder/'guard')],
                                 stdout=guard_log, stderr=subprocess.STDOUT)
        try:
            time.sleep(2)
            if guard.poll() is not None or (folder/'guard/critical_events.jsonl').stat().st_size:
                raise RuntimeError('Guard failed before the action')
            subprocess.run([str(binary), '--ros-args','--params-file',str(bound),'-p','execute:=true'],
                           stdout=motion_log,stderr=subprocess.STDOUT,check=True,timeout=25)
            time.sleep(3)
        finally:
            if guard.poll() is None:
                guard.send_signal(signal.SIGINT)
                guard.wait(timeout=25)
    guard_status = json.loads((folder/'guard/outcome.json').read_text())
    if guard_status['fault']:
        raise RuntimeError(str(guard_status['fault']))


def cross_track(relative, displacement):
    distance = np.linalg.norm(displacement)
    if distance == 0:
        return relative
    direction = displacement / distance
    return relative - np.outer(relative @ direction, direction)


def move_to_pose(position_m, orientation_xyzw, frame, *, previous, output, binary,
                 motion_seconds=5., position_tolerance_mm=3.,
                 orientation_tolerance_deg=5., max_cross_track_mm=3.):
    """Execute one right TCP goal in the URDF model base frame.

    The caller supplies a previous action log to bind the retained command.
    The result uses encoder FK and includes the log needed for the next call.
    """
    if frame != 'openarm_body_link0':
        raise ValueError('Transform the target into openarm_body_link0 before execution')
    position = np.asarray(position_m, dtype=float)
    quaternion = np.asarray(orientation_xyzw, dtype=float)
    if (position.shape != (3,) or not np.isfinite(position).all()
            or quaternion.shape != (4,) or not np.isfinite(quaternion).all()
            or abs(np.linalg.norm(quaternion) - 1.) > 1e-6
            or not 5. <= motion_seconds <= 8.
            or not 0. < position_tolerance_mm <= 3.
            or not 0. < orientation_tolerance_deg <= 5.
            or not 0. < max_cross_track_mm <= 3.):
        raise ValueError('Invalid pose or execution constraints')
    binary = Path(binary).resolve(strict=True)
    folder = Path(output).resolve()
    folder.mkdir()
    result = dict(status='blocked_preflight', log_dir=str(folder), encoder_fk_only=True)
    try:
        model = SerialChainKinematics.from_urdf_file(
            ROOT/'generated/v10_bimanual_stock_gravity.urdf', 'right')
        params, state = source_state(Path(previous), False)
        q, correction, filtered = state
        expected = q + correction - params.get('velocity_damping_s', .06) * filtered
        actual, wire = capture(folder/'anchor_receiver', expected)
        current = model.forward(actual)
        goal_rotation = Rotation.from_quat(quaternion).as_matrix()
        delta = (position - current[:3, 3]) * 1000.
        if (np.linalg.norm(delta) > 100.000001 or np.degrees(Rotation.from_matrix(
                goal_rotation @ current[:3, :3].T).magnitude()) > 5.):
            raise RuntimeError('Goal exceeds the local 100 mm / 5 degree action envelope')
        bound, anchor = prepare(folder, model, params, state, actual, wire, delta,
                                motion_seconds=motion_seconds, goal_rotation=goal_rotation)
        result['status'] = 'protection_stop'
        run_guarded(folder, bound, binary)
        result.update(assess(read_rows(folder/'motion.csv'), anchor, delta, position_tolerance_mm,
                             duration=motion_seconds + 8., orientation_tol=orientation_tolerance_deg))
        if result['status'] == 'reached' and result['peak_non_target_mm'] > max_cross_track_mm:
            result['status'] = 'outside_motion_target'
    except (OSError, RuntimeError, ValueError, IndexError, subprocess.SubprocessError) as error:
        result['error'] = str(error)
    (folder/'summary.json').write_text(json.dumps(result, indent=2) + '\n')
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--previous', type=Path, required=True)
    parser.add_argument('--restored-start', action='store_true')
    parser.add_argument('--resume-open-hold', type=Path, help='Verified open-hold CAN record for the first action')
    directions = parser.add_mutually_exclusive_group(required=True)
    directions.add_argument('--x-mm', nargs='+', type=float)
    directions.add_argument('--y-mm', nargs='+', type=float)
    directions.add_argument('--z-mm', nargs='+', type=float)
    parser.add_argument('--motion-seconds', type=float, default=5.)
    parser.add_argument('--tolerance-mm', type=float, default=3.)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--binary', type=Path, required=True)
    parser.add_argument('--execute', action='store_true', required=True)
    args = parser.parse_args()
    axis, steps = next((axis, getattr(args, f'{axis}_mm')) for axis in 'xyz'
                       if getattr(args, f'{axis}_mm') is not None)
    if (len(steps) > 3 or any(x not in (-5.,5.) for x in steps)
            or np.any(abs(np.cumsum(steps)) > 5.)
            or not 5. <= args.motion_seconds <= 8.
            or not 0 < args.tolerance_mm <= 3.):
        parser.error('Use at most three ±5 mm steps within a ±5 mm nominal envelope with 5–8 s motion and tolerance up to 3 mm')
    root = args.output.resolve()
    root.mkdir()
    print(f'LOG_DIR={root}',flush=True)
    binary = args.binary.resolve(strict=True)
    previous = args.previous
    outcomes = []
    model = SerialChainKinematics.from_urdf_file(ROOT/'generated/v10_bimanual_stock_gravity.urdf','right')
    for index, delta in enumerate(steps, 1):
        folder = root/f'action_{index}'
        folder.mkdir()
        goal_delta = np.zeros(3)
        goal_delta['xyz'.index(axis)] = delta
        item = {f'{axis}_mm': delta, 'status': 'blocked_preflight', 'log_dir': str(folder)}
        try:
            params, state = source_state(previous, index == 1 and args.restored_start)
            q,c,f = state
            damping = params.get('velocity_damping_s', .06)
            expected = q + c - damping*f
            if index == 1 and args.resume_open_hold:
                expected = feedback_and_wire(args.resume_open_hold)
            actual,wire = capture(folder/'anchor_receiver', expected)
            if index == 1 and args.resume_open_hold:
                centre = (position_codes(wire)+.5)*25/65535 - 12.5
                anchor_pose = actual.copy()
                state = [anchor_pose, centre-anchor_pose+damping*f, f]
                if np.max(abs(state[1])) > params.get('max_correction_rad', .08):
                    raise RuntimeError('Open-hold transfer exceeds correction cap')
            bound,anchor = prepare(folder, model, params, state, actual, wire, goal_delta,
                                   motion_seconds=args.motion_seconds)
            item['status']='protection_stop'
            run_guarded(folder,bound,binary)
            item.update(assess(read_rows(folder/'motion.csv'),anchor, goal_delta, args.tolerance_mm,
                               duration=args.motion_seconds + 8.))
            if item['status']=='reached' and item['peak_non_target_mm']>3.:
                item['status']='outside_motion_target'
            previous=folder
        except (OSError, RuntimeError, ValueError, IndexError, subprocess.SubprocessError) as error:
            item['error']=str(error)
            if (folder/'motion.log').exists():
                item['controller_log']=(folder/'motion.log').read_text().splitlines()[-3:]
        outcomes.append(item)
        (root/'summary.json').write_text(json.dumps(outcomes,indent=2)+'\n')
        if item['status']!='reached':
            break
    print(json.dumps(outcomes,indent=2),flush=True)
    return 0 if len(outcomes)==len(steps) and all(x['status']=='reached' for x in outcomes) else 1


if __name__ == '__main__':
    sys.exit(main())
