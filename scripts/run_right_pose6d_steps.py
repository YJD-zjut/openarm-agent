"""Run a bounded set of actual-anchored high-pose 6D step trials."""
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

from cartesian_outer_passive_guard import check_snapshot
from j4_terminal_test import position_codes
from left_can_receiver_process import Receiver
from prepare_fixed_pose_reference import ROOT, SerialChainKinematics, plan


def capture(directory, predicted):
    rx = Receiver(directory, bus='can0')
    samples = []
    try:
        deadline = time.monotonic() + 7
        while time.monotonic() < deadline:
            try:
                snapshot = rx.snapshot()
            except RuntimeError:
                time.sleep(.05)
                continue
            if snapshot['fault']:
                raise RuntimeError(str(snapshot['fault']))
            ok, wire = check_snapshot(snapshot, time.monotonic())
            if not ok:
                samples.clear()
            else:
                if not np.array_equal(position_codes(predicted), position_codes(wire)):
                    raise RuntimeError('Live CAN reference differs from previous final command')
                samples.append([snapshot['latest'][f'actual_{j}'][1]['q'] for j in range(1, 8)])
                if len(samples) >= 30:
                    if np.ptp(samples, axis=0).max() <= 2 * 25 / 65535:
                        try:
                            evidence = {
                                'clock': 'host_monotonic_seconds',
                                'snapshot_t': snapshot['snapshot_t'],
                                'selected_at_monotonic_ns': time.monotonic_ns(),
                                'selected_at_unix_ns': time.time_ns(),
                                'latest': {f'{kind}_{j}': snapshot['latest'][f'{kind}_{j}']
                                           for kind in ('actual', 'command') for j in range(1, 8)},
                            }
                            (Path(directory)/'selected_anchor.json').write_text(json.dumps(evidence, indent=2))
                        except OSError:
                            pass  # Diagnostics must not change the capture result.
                        return np.asarray(samples[-1]), wire
                    samples.pop(0)
            time.sleep(.05)
        raise RuntimeError('No stable live anchor')
    finally:
        rx.close()


def summarize(directory, displacement, motion_seconds=4):
    return_start = 8 + motion_seconds
    end_time = 14 + 2 * motion_seconds
    with (directory / 'motion.csv').open() as stream:
        rows = list(csv.DictReader(stream))
    def col(key):
        return np.array([float(row[key]) for row in rows])
    t = col('elapsed_s')
    guard = json.loads((directory / 'guard/outcome.json').read_text())
    if len(t) < 1000 or t[-1] < end_time - .1 or guard['fault']:
        raise RuntimeError('Trajectory did not finish with a healthy monitor')
    actual = np.column_stack([col(f'p{axis}_actual') for axis in 'xyz'])
    ref = np.column_stack([col(f'p{axis}_ref') for axis in 'xyz'])
    base = actual[(t >= 1) & (t < 2)].mean(axis=0)
    rel = (actual - base) * 1000
    mask = (t >= 2) & (t < end_time)
    direction = np.flatnonzero(displacement)[0]
    out = rel[(t >= return_start - 1) & (t < return_start)].mean(axis=0)
    back = rel[t >= end_time - 1].mean(axis=0)
    angle = np.degrees(col('orientation_rad'))
    m = dict(actual_xyz_mm=out.tolist(), endpoint_mm=float(np.linalg.norm(out-displacement)),
             return_mm=float(np.linalg.norm(back)), orientation_peak_deg=float(angle[mask].max()),
             orientation_out_deg=float(angle[(t >= return_start - 1) & (t < return_start)].mean()),
             orientation_return_deg=float(angle[t >= end_time - 1].mean()),
             non_target_mm=float(np.linalg.norm(np.delete(rel[mask], direction, axis=1), axis=1).max()),
             peak_tracking_mm=float(np.linalg.norm(actual[mask]-ref[mask],axis=1).max()*1000))
    for label, start, end, target in [('out',2,return_start,displacement),('back',return_start,end_time,np.zeros(3))]:
        pick = (t>=start)&(t<end)
        err = np.linalg.norm(rel[pick]-target,axis=1)
        remaining = np.maximum.accumulate(err[::-1])[::-1]
        eligible = np.flatnonzero(remaining<=2)
        m[f'{label}_sustained_2mm_s'] = float(t[pick][eligible[0]]-start) if len(eligible) else None
    return_motion = (t >= return_start) & (t < return_start + motion_seconds)
    m['return_motion_non_target_mm'] = float(
        np.linalg.norm(np.delete(rel[return_motion], direction, axis=1), axis=1).max())
    m['forward_peak_z_mm'] = float(abs(rel[(t >= 2) & (t < return_start), 2]).max())
    m['return_motion_min_z_mm'] = float(rel[return_motion, 2].min())
    return m


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--previous', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--binary', type=Path, required=True)
    parser.add_argument('--remaining', action='store_true')
    parser.add_argument('--resume-after-feedback-stop', action='store_true')
    parser.add_argument('--single', choices=['x_plus', 'x_minus', 'y_plus', 'y_minus', 'z_plus'])
    parser.add_argument('--pretransition', type=Path, help='Completed 25%% transition log to resume from')
    parser.add_argument('--motion-seconds', type=int, choices=[4, 5, 6], default=4)
    parser.add_argument('--freeze-return', action='store_true',
                        help='Freeze cumulative correction during the return motion')
    parser.add_argument('--alternate-return', action='store_true',
                        help='Run two continuous/frozen X+ pairs')
    parser.add_argument('--resume-restored-start', action='store_true',
                        help='Use the first row of the previous trial for initial CAN binding')
    parser.add_argument('--require-forward-settle', action='store_true')
    args = parser.parse_args()
    if args.resume_restored_start and (not (args.alternate_return or args.single) or args.pretransition):
        parser.error('--resume-restored-start requires --single or --alternate-return')
    if args.alternate_return and (
            args.single != 'x_plus' or args.motion_seconds != 5
            or args.freeze_return or args.pretransition):
        parser.error('--alternate-return requires --single x_plus --motion-seconds 5')
    if args.freeze_return and args.single != 'x_plus':
        parser.error('--freeze-return requires --single x_plus')
    if args.pretransition and args.single != 'x_plus':
        parser.error('--pretransition requires --single x_plus')
    root = args.output.resolve()
    root.mkdir(exist_ok=False)
    previous = args.previous
    model = SerialChainKinematics.from_urdf_file(ROOT/'generated/v10_bimanual_stock_gravity.urdf','right')
    targets = [('y_plus',[0,5,0],1),('x_plus',[5,0,0],3),('y_minus',[0,-5,0],3),
               ('x_minus',[-5,0,0],3),('z_plus',[0,0,5],3)]
    if args.remaining:
        targets = [(name, delta, 2 if name == "x_plus" else rounds)
                   for name, delta, rounds in targets if name != "y_plus"]
    if args.resume_after_feedback_stop:
        targets = [(name, delta, 1 if name == "y_minus" else rounds)
                   for name, delta, rounds in targets if name != "y_plus"]
    if args.single:
        targets = [(name, delta, 1) for name, delta, _ in targets if name == args.single]
    if args.alternate_return:
        targets = [('x_plus', [5, 0, 0], 4)]
    print(f"LOG_DIR={root}", flush=True)
    results = []
    stop = False
    for name, delta, rounds in targets:
        for index in range(1, rounds+1):
            freeze = args.freeze_return or (args.alternate_return and index % 2 == 0)
            directory = root / f'{name}_{index}'
            directory.mkdir()
            item = dict(direction=name, trial=index, status='preflight',
                        return_mode='frozen' if freeze else 'continuous')
            results.append(item)
            try:
                config = yaml.safe_load((previous/'bound.yaml').read_text())
                params = config['cartesian_position_outer_loop']['ros__parameters']
                with (previous/'motion.csv').open() as stream:
                    rows = list(csv.DictReader(stream))
                    row_index = 0 if args.resume_restored_start and len(results) == 1 else -1
                    last = rows[row_index]
                def vector(key):
                    return np.array([float(last[f'{key}{j}']) for j in range(1,8)])
                q, correction, filt = (vector(key) for key in ('q_ref','correction','dq_filtered'))
                damping = params.get('velocity_damping_s',.06)
                seed = correction-damping*filt
                if args.pretransition:
                    transition = args.pretransition
                    report = json.loads((transition/'summary.json').read_text())
                    if not report['completed'] or report['guard_fault'] is not None:
                        raise RuntimeError('Pre-transition did not complete with healthy monitor')
                    expected = q + .75 * seed
                    with (transition/'motion.csv').open() as stream:
                        final = list(csv.DictReader(stream))[-1]
                    final_command = np.array([float(final[f'q_published{j}']) for j in range(1, 8)])
                    if not np.array_equal(position_codes(expected), position_codes(final_command)):
                        raise RuntimeError('Transition final command does not match attenuated seed')
                    correction = .75 * correction
                    filt = .75 * filt
                    seed = correction - damping * filt
                    item['pretransition'] = str(transition)
                actual, wire = capture(directory/'anchor_receiver',q+seed)
                anchor = model.forward(actual)[:3,3]
                item.update(initial_actual_rad=actual.tolist(),
                            initial_correction_rad=correction.tolist(),
                            initial_filtered_velocity_rad_s=filt.tolist())
                try:
                    reference = plan(model, q, np.array(delta) / 1000, anchor=anchor, motion_seconds=args.motion_seconds)
                except RuntimeError as error:
                    item.update(status='blocked_preflight', reason=str(error))
                    break
                command = reference[:,1:]+seed
                item['preflight_max_rad'] = float(np.max(abs(command-actual)))
                if (np.any(command<model.lower_bounds) or np.any(command>model.upper_bounds)
                        or item['preflight_max_rad']>=.06):
                    item['status']='blocked_preflight'
                    item['reason']='Command envelope exceeds existing protection'
                    break
                path = directory/'reference.csv'
                np.savetxt(path,reference,delimiter=',',header='time_s,q1,q2,q3,q4,q5,q6,q7',comments='')
                params.update(execute=False,reference_csv=str(path),log=str(directory/'motion.csv'),
                              expected_initial_actual=actual.tolist(),expected_retained_reference=wire,
                              initial_correction_rad=correction.tolist(),initial_filtered_velocity_rad_s=filt.tolist())
                if freeze:
                    start = 8. + args.motion_seconds
                    params['freeze_correction_windows'] = [start, start + args.motion_seconds]
                    item['freeze_correction_windows'] = params['freeze_correction_windows']
                else:
                    params.pop('freeze_correction_windows', None)
                if args.require_forward_settle:
                    params['return_gate_s'] = 8. + args.motion_seconds
                    item['return_gate_s'] = params['return_gate_s']
                else:
                    params.pop('return_gate_s', None)
                bound = directory/'bound.yaml'
                bound.write_text(yaml.safe_dump(config))
                with (directory/'guard.log').open('w') as guard_log, (directory/'motion.log').open('w') as motion_log:
                    guard = subprocess.Popen([sys.executable,'scripts/cartesian_outer_passive_guard.py','--side','right','--output',str(directory/'guard')],stdout=guard_log,stderr=subprocess.STDOUT)
                    try:
                        time.sleep(2)
                        if guard.poll() is not None or (directory/'guard/critical_events.jsonl').stat().st_size:
                            raise RuntimeError('Guard failed during preflight')
                        item['status']='executing'
                        subprocess.run([str(args.binary),'--ros-args','--params-file',str(bound),'-p','execute:=true'],
                                       stdout=motion_log,stderr=subprocess.STDOUT,check=True,timeout=35)
                        time.sleep(3)
                    finally:
                        if guard.poll() is None:
                            guard.send_signal(signal.SIGINT)
                            guard.wait(timeout=25)
                item.update(summarize(directory,np.array(delta),args.motion_seconds))
                item['motion_seconds_per_leg'] = args.motion_seconds
                if freeze:
                    with (directory/'motion.csv').open() as stream:
                        frozen = [
                            [float(row[f'correction{j}']) for j in range(1, 8)]
                            for row in csv.DictReader(stream)
                            if start <= float(row['reference_time_s']) < start + args.motion_seconds
                        ]
                    item['frozen_correction_span_rad'] = float(np.ptp(frozen, axis=0).max())
                    if item['frozen_correction_span_rad'] > 1e-10:
                        raise RuntimeError('Return correction was not frozen as requested')
                item['status']='complete'
                previous=directory
                if item['non_target_mm']>3 or item['endpoint_mm']>3 or item['return_mm']>3 or item['orientation_peak_deg']>5:
                    item['status']='outside_stage_targets'
            except (RuntimeError, ValueError, subprocess.SubprocessError) as error:
                item['reason'] = str(error)
                motion_log_path = directory / 'motion.log'
                if motion_log_path.exists():
                    messages = motion_log_path.read_text().splitlines()
                    if messages:
                        item['controller_last_message'] = messages[-1]
                    if any('Forward hold did not settle; return not started' in msg for msg in messages):
                        item['status'] = 'forward_settle_timeout'
                stop=True
            finally:
                (root/'summary.json').write_text(json.dumps(results,indent=2)+'\n')
            if stop:
                break
        if stop:
            break

    print(json.dumps(results, indent=2), flush=True)


if __name__=='__main__':
    main()
