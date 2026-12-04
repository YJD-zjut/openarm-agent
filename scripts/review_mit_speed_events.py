#!/usr/bin/env python3
"""Offline event review only: imports no CAN/ROS and sends no commands."""
import csv
import hashlib
import json
from pathlib import Path
from analyze_mit_tracking_offline import decode_command, decode_feedback
from evaluate_mit_fixed_trial import encoding_profile

ROOT = Path(__file__).resolve().parents[1]


def review(folder, ranges, output):
    events = [json.loads(x) for x in (folder/'monitor_events.jsonl').read_text().splitlines()]
    event = next(e for e in events if e.get('decision') == 'halt')
    center = event['current']['t']
    raw = (folder/'raw_can.jsonl').read_bytes()
    commands, samples = {}, {j: [] for j in range(1, 8)}
    for line in raw.splitlines():
        r = json.loads(line)
        if r.get('bus', 'can0') != 'can0':
            continue
        t, ident, data = r['t'], r['id'], bytes.fromhex(r['data'])
        if len(data) != 8:
            continue
        if 1 <= ident <= 7 and data[:7] != b'\xff'*7:
            commands[ident] = (t, decode_command(data, *ranges[ident]))
        if not 17 <= ident <= 23 or not center-1.2 <= t <= center+1.2:
            continue
        j = ident-16
        f = decode_feedback(data, *ranges[j], j)
        ct, c = commands[j]
        s = dict(t=t, relative_sec=t-center, phase=r['phase'], joint=j,
                 q=f['q'], v=f['v'], effort=f['effort'], state=f['state'],
                 q_code=int.from_bytes(data[1:3], 'big'),
                 v_code=(data[3]<<4)|(data[4]>>4), command_age=t-ct,
                 reference=c['q'], target_velocity_code=c['v_code'],
                 kp=c['kp'], kd=c['kd'], ff=c['ff'])
        previous = samples[j]
        s['receive_gap_sec'] = t-previous[-1]['t'] if previous else None
        s['adjacent_position_velocity'] = ((s['q']-previous[-1]['q'])/s['receive_gap_sec']) if previous else None
        samples[j].append(s)
    summary = {}
    rows = []
    for j, data in samples.items():
        d = [s for s in data if abs(s['relative_sec']) <= 1]
        for a, b in zip(data, data[1:]):
            assert b['t'] > a['t'], 'Non-increasing feedback receive timestamps'
        rows.extend(d)
        trigger = min(data, key=lambda s: abs(s['relative_sec']))
        integral = sum((a['v']+b['v'])*.5*(b['t']-a['t']) for a,b in zip(d,d[1:]))
        summary[j] = dict(trigger_sample=trigger,
            max_abs_reported_velocity=max(abs(s['v']) for s in d),
            max_abs_adjacent_position_velocity=max(abs(s['adjacent_position_velocity']) for s in d if s['adjacent_position_velocity'] is not None),
            reported_over_025_samples=sum(abs(s['v'])>.25 for s in d),
            position_delta_rad=d[-1]['q']-d[0]['q'],
            integrated_reported_velocity_rad=integral,
            integral_minus_position_delta_rad=integral-(d[-1]['q']-d[0]['q']),
            zero_code_bias_sensitivity_rad=integral + ranges[j][0]/4095*(d[-1]['t']-d[0]['t'])-(d[-1]['q']-d[0]['q']),
            max_receive_gap_sec=max(s['receive_gap_sec'] for s in d),
            max_command_age_sec=max(s['command_age'] for s in d),
            kp_values=sorted(set(s['kp'] for s in d)),
            kd_values=sorted(set(s['kd'] for s in d)),
            target_velocity_codes=sorted(set(s['target_velocity_code'] for s in d)))
    with output.with_suffix('.csv').open('x') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader()
        w.writerows(sorted(rows, key=lambda s: s['t']))
    result = dict(offline_only=True, execution_allowed=False, source=str(folder),
        raw_sha256=hashlib.sha256(raw).hexdigest(), trigger=event, joints=summary,
        limitations=['Host receive times are not motor sampling timestamps.',
                    'Adjacent derivatives are quantized; integration is diagnostic, not a calibrated sensor test.',
                    'Post-trigger data follow a retained target; these are not uninterrupted trajectory data.',
                    'No threshold changes or causal gain conclusions follow automatically.'])
    with output.open('x') as f:
        json.dump(result, f, indent=2)
    return result


if __name__ == '__main__':
    ranges = encoding_profile(json.loads((ROOT/'results/mit_round1_20261105/current_motor_ranges.json').read_text()))
    for name in ['mit_A_original_20261105_01', 'mit_A_precondition_20261105_01']:
        r = review(ROOT/'logs'/name, ranges, ROOT/'results/mit_round1_20261105'/f'{name}_speed_review.json')
        print(name, json.dumps({j:r['joints'][j] for j in [1,4]}))
