"""Decode saved MIT frames and compare absolute tracking errors; no robot I/O."""
import argparse
import hashlib
import json
import math
from pathlib import Path
from statistics import mean


# The tested Stage3 SDK motor-type table, not measured shaft torque limits.
RANGES = {1: (45, 54), 2: (45, 54), 3: (8, 28), 4: (8, 28),
          5: (30, 10), 6: (30, 10), 7: (30, 10)}


def signed(code, maximum, bits=12):
    return code * (2 * maximum) / ((1 << bits) - 1) - maximum


def decode_command(data, vmax, tmax):
    if len(data) != 8 or data[:7] == b'\xff' * 7:
        raise ValueError('Not a normal eight-byte MIT command')
    v = (data[2] << 4) | (data[3] >> 4)
    kp = ((data[3] & 15) << 8) | data[4]
    kd = (data[5] << 4) | (data[6] >> 4)
    tau = ((data[6] & 15) << 8) | data[7]
    return {'q': signed(int.from_bytes(data[:2], 'big'), 12.5, 16),
            'v': signed(v, vmax), 'kp': kp * 500 / 4095,
            'kd': kd * 5 / 4095, 'ff': signed(tau, tmax),
            'v_code': v, 'ff_code': tau, 'kp_code': kp, 'kd_code': kd}


def decode_feedback(data, vmax, tmax, joint):
    if len(data) != 8 or data[0] & 15 != joint:
        raise ValueError('Wrong motor or malformed state')
    return {'q': signed(int.from_bytes(data[1:3], 'big'), 12.5, 16),
            'v': signed((data[3] << 4) | (data[4] >> 4), vmax),
            'effort': signed(((data[4] & 15) << 8) | data[5], tmax),
            'state': data[0] >> 4, 'mos': data[6], 'rotor': data[7]}


def target_motion_semantics(start_command, start_actual, end_command, end_actual):
    return {
        'reference_increment_rad': end_command - start_command,
        'initial_reference_error_rad': start_command - start_actual,
        'target_relative_to_initial_actual_rad': end_command - start_actual,
        'actual_increment_rad': end_actual - start_actual,
        'final_reference_error_rad': end_command - end_actual,
    }


def analyze(path):
    commands, pairs, special = {}, {j: [] for j in RANGES}, []
    unpaired = 0
    for line in path.open():
        r = json.loads(line)
        ident, t, data = r['id'], r['t'], bytes.fromhex(r['data'])
        if 1 <= ident <= 7:
            if data[:7] == b'\xff' * 7:
                special.append(r)
                continue
            commands[ident] = (t, decode_command(data, *RANGES[ident]))
        elif 17 <= ident <= 23:
            j = ident - 16
            a = decode_feedback(data, *RANGES[j], j)
            if j not in commands or not 0 <= t - commands[j][0] <= .025:
                unpaired += 1
                continue
            c = commands[j][1]
            error = c['q'] - a['q']
            predicted = c['kp'] * error + c['kd'] * (c['v'] - a['v']) + c['ff']
            pairs[j].append({'t': t, 'phase': r['phase'], 'command': c,
                             'actual': a, 'error': error, 'predicted': predicted})
    report = {'offline_only': True, 'source': str(path),
              'source_sha256': hashlib.sha256(path.read_bytes()).hexdigest(),
              'pairing_max_age_sec': .025, 'unpaired_feedback': unpaired,
              'special_commands': special, 'joints': {},
              'limitations': 'Effort and PD estimates use tested SDK ranges, not independent shaft torque. J3/J4 historical VMAX readback was 10 versus SDK 8; do not infer current-loop limits or physical gain calibration.'}
    for j, rows in pairs.items():
        item = {'sdk_vmax_tmax': RANGES[j], 'paired_frames': len(rows),
                'state_codes': sorted({r['actual']['state'] for r in rows}),
                'maximum_paired_feedback_gap_sec': max((b['t']-a['t'] for a,b in zip(rows, rows[1:])), default=None),
                'max_reported_mos': max((r['actual']['mos'] for r in rows), default=None),
                'max_reported_rotor': max((r['actual']['rotor'] for r in rows), default=None),
                'phases': {}}
        for phase in dict.fromkeys(r['phase'] for r in rows):
            selected = [r for r in rows if r['phase'] == phase]
            if not selected:
                continue
            end = selected[-1]['t']
            tail = [r for r in selected if r['t'] >= end - 2]
            item['phases'][phase] = {
                'samples': len(selected),
                'error_range_deg': [math.degrees(min(r['error'] for r in selected)), math.degrees(max(r['error'] for r in selected))],
                'positive_error_fraction': mean(r['error'] > 0 for r in selected),
                'tail_command_rad': mean(r['command']['q'] for r in tail),
                'tail_actual_rad': mean(r['actual']['q'] for r in tail),
                'tail_error_deg': math.degrees(mean(r['error'] for r in tail)),
                'tail_p_term_sdk': mean(r['command']['kp'] * r['error'] for r in tail),
                'tail_d_term_sdk': mean(r['command']['kd'] * (r['command']['v'] - r['actual']['v']) for r in tail),
                'tail_ff_term_sdk': mean(r['command']['ff'] for r in tail),
                'tail_command_velocity_sdk': mean(r['command']['v'] for r in tail),
                'tail_actual_velocity_sdk': mean(r['actual']['v'] for r in tail),
                'tail_reported_effort_sdk': mean(r['actual']['effort'] for r in tail),
                'tail_predicted_pd_sdk': mean(r['predicted'] for r in tail),
                'pd_effort_mae_sdk': mean(abs(r['predicted'] - r['actual']['effort']) for r in selected),
                'v_codes': sorted({r['command']['v_code'] for r in selected}),
                'ff_codes': sorted({r['command']['ff_code'] for r in selected}),
                'kp_values': sorted({r['command']['kp'] for r in selected}),
                'kd_values': sorted({r['command']['kd'] for r in selected})}
        if 'baseline' in item['phases'] and 'endpoint_observation' in item['phases']:
            baseline = item['phases']['baseline']
            endpoint = item['phases']['endpoint_observation']
            item['motion_semantics'] = target_motion_semantics(
                baseline['tail_command_rad'], baseline['tail_actual_rad'],
                endpoint['tail_command_rad'], endpoint['tail_actual_rad'])
        report['joints'][str(j)] = item
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('capture', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    report = analyze(args.capture)
    with args.output.open('x') as output:
        json.dump(report, output, indent=2)
    for j in ('2', '4', '6'):
        print(json.dumps({'joint': j, **report['joints'][j]}, indent=2))


if __name__ == '__main__':
    main()
