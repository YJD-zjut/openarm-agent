"""Replay saved right-arm frames with the verified VMAX10 encoding profile."""
import json
import argparse
from pathlib import Path
import tempfile

import numpy as np
import analyze_mit_tracking_offline as decoder
from analyze_interruption_trial_offline import snapshot, ROOT
from controllers.serial_chain_kinematics import SerialChainKinematics


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input', type=Path, default=ROOT / 'logs/vmax10_actual_x20_execution_20261029_01.json')
    parser.add_argument('--output', type=Path, default=ROOT / 'logs/vmax10_actual_x20_joint_analysis_20261029.json')
    args = parser.parse_args()
    source, output = args.input, args.output
    if output.exists():
        parser.error('Choose a new output; preserve existing analyses')
    data = json.loads(source.read_text())
    assert data['completed'] and data['fault'] is None
    decoder.RANGES = dict(decoder.RANGES)
    decoder.RANGES.update({3: (10, 28), 4: (10, 28)})
    with tempfile.NamedTemporaryFile(mode='w+', suffix='.jsonl') as stream:
        for row in data['rows']:
            if row['bus'] == 'can0':
                stream.write(json.dumps(row) + '\n')
        stream.flush()
        report = decoder.analyze(Path(stream.name))
    report['source'] = str(source)
    report['limitations'] = 'VMAX10 for right J3/J4; effort is SDK telemetry, not independent shaft torque. Sensitivity is not a causal motor diagnosis.'
    report.pop('source_sha256')
    kin = SerialChainKinematics.from_urdf_file(ROOT / 'generated/v10_bimanual_stock_gravity.urdf', 'right')
    q = snapshot(data['rows'], 'post_publish', 'last')
    c = snapshot(data['rows'], 'post_publish', 'last', True)
    goal = kin.forward(c)[:3, 3]
    p = kin.forward(q)[:3, 3]
    for j in range(1, 8):
        item = report['joints'][str(j)]
        a, b = item['phases']['preflight'], item['phases']['post_publish']
        item['motion_semantics'] = decoder.target_motion_semantics(a['tail_command_rad'], a['tail_actual_rad'], b['tail_command_rad'], b['tail_actual_rad'])
        hypothetical = q.copy()
        hypothetical[j - 1] = c[j - 1]
        hp = kin.forward(hypothetical)[:3, 3]
        item['single_joint_substitution_mm'] = ((hp - p) * 1000).tolist()
        item['hypothetical_remaining_error_mm'] = float(np.linalg.norm(goal - hp) * 1000)
        print(json.dumps({'joint': j, 'final_error_deg': b['tail_error_deg'],
                          'p': b['tail_p_term_sdk'], 'ff': b['tail_ff_term_sdk'],
                          'feedback_effort': b['tail_reported_effort_sdk'],
                          'effort_mae': b['pd_effort_mae_sdk'],
                          'substitution_mm': item['single_joint_substitution_mm'],
                          'remaining_mm': item['hypothetical_remaining_error_mm']}))
    with output.open('x') as file:
        json.dump(report, file, indent=2)


if __name__ == '__main__':
    main()
