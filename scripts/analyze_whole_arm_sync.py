#!/usr/bin/env python3
"""Reconstruct bounded-age seven-axis CAN snapshots and model FK offline."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import sys

from analyze_mit_tracking_offline import decode_command, decode_feedback

ROOT = Path(__file__).resolve().parents[1]


def snapshots(rows, ranges, period=0.05, max_age=0.025):
    if period <= 0 or max_age <= 0:
        raise ValueError('period and max_age must be positive')
    state, result, rejected = {}, [], 0
    next_time, previous_time = None, None
    for row in rows:
        if row.get('bus', 'can0') != 'can0':
            continue
        t, ident, phase = float(row['t']), row['id'], row['phase']
        if previous_time is not None and t < previous_time:
            raise ValueError('CAN rows must be time ordered on can0')
        previous_time = t
        data = bytes.fromhex(row['data'])
        if len(data) != 8:
            continue
        if 1 <= ident <= 7 and data[:7] != b'\xff' * 7:
            state[('command', ident)] = (t, phase, decode_command(data, *ranges[ident]))
        elif 17 <= ident <= 23 and data[0] & 15 == ident - 16:
            j = ident - 16
            state[('actual', j)] = (t, phase, decode_feedback(data, *ranges[j], j))
        else:
            continue
        if next_time is None:
            next_time = t
        if t < next_time:
            continue
        next_time = t + period
        all_values = [state.get((kind, j)) for kind in ('command', 'actual') for j in range(1, 8)]
        if any(v is None or v[1] != phase or not 0 <= t - v[0] <= max_age for v in all_values):
            rejected += 1
            continue
        result.append({'t': t, 'phase': phase,
                       'command_rad': [state[('command', j)][2]['q'] for j in range(1, 8)],
                       'actual_rad': [state[('actual', j)][2]['q'] for j in range(1, 8)],
                       'command_velocity_rad_s': [state[('command', j)][2]['v'] for j in range(1, 8)],
                       'actual_velocity_rad_s': [state[('actual', j)][2]['v'] for j in range(1, 8)],
                       'reported_effort_sdk': [state[('actual', j)][2]['effort'] for j in range(1, 8)],
                       'kp': [state[('command', j)][2]['kp'] for j in range(1, 8)],
                       'kd': [state[('command', j)][2]['kd'] for j in range(1, 8)],
                       'feedforward_sdk': [state[('command', j)][2]['ff'] for j in range(1, 8)],
                       'motor_states': [state[('actual', j)][2]['state'] for j in range(1, 8)],
                       'max_age_sec': max(t - v[0] for v in all_values)})
    return result, rejected


def phase_metrics(samples, movement_phase, hold_phase, min_excitation=0.01):
    moving = [s for s in samples if s['phase'] == movement_phase]
    holding = [s for s in samples if s['phase'] == hold_phase]
    if len(moving) < 2:
        raise ValueError('motion phase requires at least two synchronized samples')
    result = []
    for j in range(7):
        start_ref, target_ref = moving[0]['command_rad'][j], moving[-1]['command_rad'][j]
        start_actual = moving[0]['actual_rad'][j]
        delta = target_ref - start_ref
        direction = 1 if delta >= 0 else -1
        excited = abs(delta) >= min_excitation
        threshold = max(abs(delta) * .1, .001)
        command_time = next((s['t'] for s in moving if direction*(s['command_rad'][j]-start_ref) >= threshold), None)
        actual_time = next((s['t'] for s in moving if direction*(s['actual_rad'][j]-start_actual) >= threshold), None)
        follow = moving + holding
        overshoot = max(0.0, max(direction*(s['actual_rad'][j]-target_ref) for s in follow)) if excited else None
        errors = [s['command_rad'][j]-s['actual_rad'][j] for s in moving]
        result.append({'joint': j+1, 'reference_delta_rad': delta, 'actual_delta_rad': moving[-1]['actual_rad'][j]-start_actual,
                       'initial_reference_error_rad': start_ref-start_actual, 'excited': excited,
                       'motion_rmse_rad': math.sqrt(sum(e*e for e in errors)/len(errors)),
                       'motion_max_abs_error_rad': max(abs(e) for e in errors),
                       'response_latency_sec': (actual_time-command_time if excited and command_time is not None and actual_time is not None and actual_time >= command_time else None),
                       'response_threshold_rad': threshold if excited else None,
                       'overshoot_vs_final_reference_rad': overshoot,
                       'hold_end_error_rad': (holding[-1]['command_rad'][j]-holding[-1]['actual_rad'][j]) if holding else None})
    return result


def return_residual(samples, initial_phase, return_phase):
    initial = [s for s in samples if s['phase'] == initial_phase]
    returned = [s for s in samples if s['phase'] == return_phase]
    if not initial or not returned or returned[0]['t'] <= initial[-1]['t']:
        return {'available': False, 'reason': 'Missing or incorrectly ordered initial/return phases'}
    first, last = initial[-1], returned[-1]
    result = {'available': True, 'initial_phase': initial_phase, 'return_phase': return_phase,
              'actual_joint_residual_rad': [b-a for a, b in zip(first['actual_rad'], last['actual_rad'])],
              'reference_joint_residual_rad': [b-a for a, b in zip(first['command_rad'], last['command_rad'])]}
    if 'actual_model_xyz_m' in first and 'actual_model_xyz_m' in last:
        result['actual_model_xyz_residual_m'] = [b-a for a, b in zip(first['actual_model_xyz_m'], last['actual_model_xyz_m'])]
        result['reference_model_xyz_residual_m'] = [b-a for a, b in zip(first['command_model_xyz_m'], last['command_model_xyz_m'])]
    return result


def cartesian_metrics(samples, phase, max_gap=0.2):
    data = [s for s in samples if s['phase'] == phase]
    if len(data) < 2:
        return {'available': False, 'reason': 'Insufficient snapshots'}
    gaps = [b['t'] - a['t'] for a, b in zip(data, data[1:])]
    errors = [[a-b for a, b in zip(s['actual_model_xyz_m'], s['command_model_xyz_m'])] for s in data]
    return {'available': True, 'samples': len(data), 'duration_sec': data[-1]['t']-data[0]['t'],
            'max_gap_sec': max(gaps), 'continuous': max(gaps) <= max_gap,
            'axis_rmse_m': [math.sqrt(sum(e[i]**2 for e in errors)/len(errors)) for i in range(3)],
            'axis_max_abs_error_m': [max(abs(e[i]) for e in errors) for i in range(3)],
            'vector_rmse_m': math.sqrt(sum(sum(x*x for x in e) for e in errors)/len(errors)),
            'reference_delta_m': [b-a for a, b in zip(data[0]['command_model_xyz_m'], data[-1]['command_model_xyz_m'])],
            'actual_delta_m': [b-a for a, b in zip(data[0]['actual_model_xyz_m'], data[-1]['actual_model_xyz_m'])]}


def observation_drift(samples, phase, required_duration=10.0, max_gap=0.2):
    data = [s for s in samples if s['phase'] == phase]
    if len(data) < 2:
        return {'available': False, 'reason': 'Insufficient snapshots'}
    duration = data[-1]['t'] - data[0]['t']
    max_seen_gap = max(b['t'] - a['t'] for a, b in zip(data, data[1:]))
    result = {'available': True, 'duration_sec': duration, 'max_gap_sec': max_seen_gap,
              'required_duration_sec': required_duration,
              'sufficient_observation': duration >= required_duration and max_seen_gap <= max_gap,
              'joint_actual_delta_rad': [b-a for a, b in zip(data[0]['actual_rad'], data[-1]['actual_rad'])],
              'joint_reference_delta_rad': [b-a for a, b in zip(data[0]['command_rad'], data[-1]['command_rad'])],
              'joint_actual_span_rad': [max(s['actual_rad'][i] for s in data)-min(s['actual_rad'][i] for s in data) for i in range(7)],
              'model_actual_delta_m': [b-a for a, b in zip(data[0]['actual_model_xyz_m'], data[-1]['actual_model_xyz_m'])],
              'model_reference_delta_m': [b-a for a, b in zip(data[0]['command_model_xyz_m'], data[-1]['command_model_xyz_m'])],
              'model_actual_axis_span_m': [max(s['actual_model_xyz_m'][i] for s in data)-min(s['actual_model_xyz_m'][i] for s in data) for i in range(3)],
              'physical_stop_verified': False}
    return result


REQUIRED_CONDITIONS = ('trajectory_sha256', 'library_sha256', 'controller_config_sha256', 'urdf_sha256',
                       'tool_frame', 'payload', 'gravity_config', 'control_interface', 'duration_sec', 'phase_schema')


def compare_conditions(baseline, candidate):
    missing = [key for key in REQUIRED_CONDITIONS if key not in baseline or key not in candidate or baseline[key] is None or candidate[key] is None]
    different = [key for key in REQUIRED_CONDITIONS if key not in missing and baseline[key] != candidate[key]]
    # Libraries must differ for many isolated gain builds. A changed library requires
    # separate evidence that only the intended single parameter was modified.
    return {'comparable_without_change_evidence': not missing and not different,
            'missing': missing, 'different': different,
            'note': 'A differing library requires a reviewed source diff and proof of exactly one parameter change; never auto-approve it.'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('capture', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--j34-vmax', type=float, choices=(8, 10), required=True)
    parser.add_argument('--urdf', type=Path, required=True)
    parser.add_argument('--motion-phase', default='motion')
    parser.add_argument('--hold-phase', default='post_publish')
    parser.add_argument('--initial-phase', default='preflight')
    parser.add_argument('--return-phase', default=None, help='Explicit phase at the end of return; omitted means unavailable')
    parser.add_argument('--period', type=float, default=.05)
    parser.add_argument('--max-age', type=float, default=.025)
    parser.add_argument('--observation-duration', type=float, default=10.0)
    parser.add_argument('--max-gap', type=float, default=.2)
    args = parser.parse_args()
    if args.observation_duration <= 0 or args.max_gap <= 0:
        parser.error('observation duration and maximum gap must be positive')
    raw = args.capture.read_bytes()
    rows = ([json.loads(line) for line in raw.splitlines() if line.strip()] if args.capture.suffix == '.jsonl'
            else json.loads(raw)['rows'])
    ranges = {1: (45, 54), 2: (45, 54), 3: (args.j34_vmax, 28), 4: (args.j34_vmax, 28),
              5: (30, 10), 6: (30, 10), 7: (30, 10)}
    samples, rejected = snapshots(rows, ranges, args.period, args.max_age)
    sys.path.insert(0, str(ROOT / 'src'))
    from controllers.serial_chain_kinematics import SerialChainKinematics
    kin = SerialChainKinematics.from_urdf_file(args.urdf, 'right')
    for sample in samples:
        sample['command_model_xyz_m'] = kin.forward(sample['command_rad'])[:3, 3].tolist()
        sample['actual_model_xyz_m'] = kin.forward(sample['actual_rad'])[:3, 3].tolist()
    result = {'offline_only': True, 'source': str(args.capture), 'source_sha256': hashlib.sha256(raw).hexdigest(),
              'urdf_sha256': hashlib.sha256(args.urdf.read_bytes()).hexdigest(),
              'frame': kin.base_link, 'tip_frame': kin.tip_link, 'period_sec': args.period,
              'max_age_sec': args.max_age, 'rejected_snapshots': rejected,
              'limitations': ['Zero-order hold snapshots are bounded-age, not simultaneous measurements.',
                              'FK is model-derived and not independently verified physical TCP motion.',
                              'Latency measures first 10% response relative to initial actual position, not causal delay; pre-existing motion can invalidate it.',
                              'Overshoot is measured against final reference, not against a static target reached during motion.',
                              'No return residual is inferred without an explicitly identified return phase.'],
              'joint_metrics': phase_metrics(samples, args.motion_phase, args.hold_phase),
              'cartesian_motion': cartesian_metrics(samples, args.motion_phase, args.max_gap),
              'observation_drift': observation_drift(samples, args.hold_phase, args.observation_duration, args.max_gap),
              'return_residual': (return_residual(samples, args.initial_phase, args.return_phase)
                                  if args.return_phase else {'available': False, 'reason': 'Return phase not specified'}),
              'snapshots': samples}
    with args.output.open('x') as out:
        json.dump(result, out, indent=2, allow_nan=False)
    print(f"{len(samples)} snapshots, {rejected} rejected; {args.output}")


if __name__ == '__main__':
    main()
