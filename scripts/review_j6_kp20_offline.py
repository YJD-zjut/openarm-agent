"""Counterfactual J6 stiffness accounting on saved frames. No hardware I/O."""
import argparse
import json
import math
from pathlib import Path

from analyze_mit_tracking_offline import RANGES, decode_command, decode_feedback


def encoded_kp(value):
    if not math.isfinite(value) or not 0 <= value <= 500:
        raise ValueError('Invalid protocol Kp')
    return int(value*4095/500)*500/4095


def fixed_state_p_change(old_kp, new_kp, error):
    if not all(math.isfinite(v) for v in (old_kp, new_kp, error)):
        raise ValueError('Nonfinite accounting input')
    return (new_kp-old_kp)*error


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--directory', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    assert not args.output.exists()
    source = args.directory/'can.jsonl'
    latest, rows = None, []
    new = encoded_kp(20.)
    for line in source.open():
        r = json.loads(line)
        data = bytes.fromhex(r['data'])
        if r['id'] == 6 and len(data) == 8 and data[:7] != b'\xff'*7:
            latest = (r['t'], decode_command(data, *RANGES[6]))
        elif r['id'] == 22 and latest is not None and 0 <= r['t']-latest[0] <= .025:
            actual = decode_feedback(data, *RANGES[6], 6)
            command = latest[1]
            error = command['q']-actual['q']
            old_effect = command['kp']*error + command['kd']*(command['v']-actual['v']) + command['ff']
            change = fixed_state_p_change(command['kp'], new, error)
            rows.append({'t': r['t'], 'phase': r['phase'], 'old_kp': command['kp'],
                         'error_rad': error, 'additional_p_sdk': change,
                         'old_pd_ff_sdk': old_effect,
                         'counterfactual_pd_ff_sdk': old_effect+change})
    assert rows
    endpoint = [r for r in rows if r['phase'] == 'endpoint_observation']
    assert endpoint
    tail = [r for r in endpoint if r['t'] >= endpoint[-1]['t']-2]
    mean = lambda key: sum(r[key] for r in tail)/len(tail)
    old = mean('old_kp')
    error = mean('error_rad')
    report = {
        'offline_only': True, 'deployment_allowed': False, 'source': str(source),
        'candidate_nominal_kp': 20., 'candidate_encoded_kp': new,
        'baseline_encoded_kp': old, 'encoded_kp_ratio': new/old,
        'paired_j6_frames': len(rows),
        'additional_p_range_sdk': [min(r['additional_p_sdk'] for r in rows), max(r['additional_p_sdk'] for r in rows)],
        'fixed_state_counterfactual_total_range_sdk': [min(r['counterfactual_pd_ff_sdk'] for r in rows), max(r['counterfactual_pd_ff_sdk'] for r in rows)],
        'endpoint_error_deg': math.degrees(error),
        'endpoint_additional_p_sdk_at_same_state': mean('additional_p_sdk'),
        'endpoint_old_pd_ff_sdk': mean('old_pd_ff_sdk'),
        'endpoint_counterfactual_pd_ff_sdk': mean('counterfactual_pd_ff_sdk'),
        'constant_required_p_hypothesis_error_deg': math.degrees(error)*old/new,
        'constant_required_p_hypothesis_improvement_deg': math.degrees(error)*(1-old/new),
        'limitations': 'Counterfactual arithmetic at recorded states, not dynamics simulation, safe torque bound, response prediction or proof of current headroom. Constant required P assumes unchanged load/friction/equilibrium; unverified. No gains or references written.'}
    with args.output.open('x') as stream:
        json.dump(report, stream, indent=2)
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
