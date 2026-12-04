#!/usr/bin/env python3
"""Offline analysis of recorded CAN frames; never connects to the robot."""
import argparse
import hashlib
import json
import math
from collections import Counter
from pathlib import Path

from analyze_mit_tracking_offline import decode_command, decode_feedback


def analyze(rows, ranges, bus='can0', max_age=0.025):
    commands = {}
    samples = {j: [] for j in range(1, 8)}
    rejected = Counter()
    for row in rows:
        if row.get('bus', bus) != bus:
            continue
        ident, t = row['id'], float(row['t'])
        data = bytes.fromhex(row['data'])
        if 1 <= ident <= 7:
            if len(data) == 8 and data[:7] != b'\xff' * 7:
                commands[ident] = (t, decode_command(data, *ranges[ident]))
        elif 17 <= ident <= 23:
            joint = ident - 16
            if len(data) != 8 or data[0] & 15 != joint:
                rejected['malformed_feedback'] += 1
                continue
            if joint not in commands or not 0 <= t - commands[joint][0] <= max_age:
                rejected['unpaired_feedback'] += 1
                continue
            command = commands[joint][1]
            actual = decode_feedback(data, *ranges[joint], joint)
            samples[joint].append((t, row['phase'], command, actual))

    report = {'joints': {}, 'rejected': dict(rejected), 'pairing_max_age_sec': max_age,
              'limitations': ['SDK-decoded motor values are not independently calibrated shaft torque.',
                              'RMSE is sample-weighted, not time-weighted; compare only equivalent sampling.',
                              'FK, settling and response time require synchronized data and explicit phase boundaries.',
                              'Controller reference is not necessarily the planned task-space trajectory.']}
    for j, entries in samples.items():
        phases = {}
        for phase in dict.fromkeys(e[1] for e in entries):
            data = [e for e in entries if e[1] == phase]
            errors = [e[2]['q'] - e[3]['q'] for e in data]
            phases[phase] = {
                'samples': len(data), 'duration_sec': data[-1][0] - data[0][0],
                'max_gap_sec': max((b[0] - a[0] for a, b in zip(data, data[1:])), default=None),
                'rmse_rad': math.sqrt(sum(x*x for x in errors) / len(errors)),
                'max_abs_error_rad': max(map(abs, errors)),
                'first_command_rad': data[0][2]['q'], 'last_command_rad': data[-1][2]['q'],
                'first_actual_rad': data[0][3]['q'], 'last_actual_rad': data[-1][3]['q'],
                'last_error_rad': errors[-1],
                'actual_velocity_peak_sdk': max(abs(e[3]['v']) for e in data),
                'feedback_effort_min_max_sdk': [min(e[3]['effort'] for e in data), max(e[3]['effort'] for e in data)],
                'kp_values_encoded': sorted({round(e[2]['kp'], 4) for e in data}),
                'kd_values_encoded': sorted({round(e[2]['kd'], 4) for e in data}),
                'state_codes': sorted({e[3]['state'] for e in data}),
            }
        report['joints'][str(j)] = {'paired_samples': len(entries), 'phases': phases}
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('capture', type=Path, help='JSON with rows or JSONL CAN frames')
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--j34-vmax', type=float, required=True, choices=(8, 10),
                        help='Explicitly select the documented encoding range for this capture')
    args = parser.parse_args()
    raw = args.capture.read_bytes()
    if args.capture.suffix == '.jsonl':
        rows = [json.loads(line) for line in raw.splitlines() if line.strip()]
    else:
        rows = json.loads(raw)['rows']
    ranges = {1: (45, 54), 2: (45, 54), 3: (args.j34_vmax, 28), 4: (args.j34_vmax, 28),
              5: (30, 10), 6: (30, 10), 7: (30, 10)}
    report = analyze(rows, ranges)
    report.update({'source': str(args.capture), 'sha256': hashlib.sha256(raw).hexdigest(),
                   'decode_ranges': ranges, 'offline_only': True})
    with args.output.open('x') as out:
        json.dump(report, out, indent=2, allow_nan=False)
    print(f"Analyzed {len(rows)} frames; report: {args.output}")


if __name__ == '__main__':
    main()
