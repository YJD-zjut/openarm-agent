"""Bind the 25% pre-transition to a fresh right-arm holding state."""
import argparse
import csv
from pathlib import Path

import numpy as np
import yaml

from j4_terminal_test import position_codes
from prepare_fixed_pose_reference import ROOT, SerialChainKinematics
from run_right_pose6d_steps import capture


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('previous', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    output = args.output.resolve()
    output.mkdir(exist_ok=False)
    print(f'LOG_DIR={output}', flush=True)
    with (args.previous / 'motion.csv').open() as stream:
        last = list(csv.DictReader(stream))[-1]
    config = yaml.safe_load((args.previous / 'bound.yaml').read_text())
    params = config['cartesian_position_outer_loop']['ros__parameters']
    if params['side'] != 'right' or params['mode'] != 'closed':
        raise RuntimeError('Expected the prior right-arm closed-loop run')

    def joints(field):
        return np.array([float(last[f'{field}{j}']) for j in range(1, 8)])

    nominal = joints('q_ref')
    offset = joints('correction') - params.get('velocity_damping_s', .06) * joints('dq_filtered')
    actual, wire = capture(output / 'anchor_receiver', nominal + offset)
    times = np.linspace(0, 22, 1101)
    u = np.clip((times - 2) / 8, 0, 1)
    blend = u**3 * (10 + u * (-15 + 6*u))
    reference = nominal + (1 - .25 * blend[:, None]) * offset
    model = SerialChainKinematics.from_urdf_file(
        ROOT / 'generated/v10_bimanual_stock_gravity.urdf', 'right')
    velocity = np.gradient(reference, .02, axis=0)
    acceleration = np.gradient(velocity, .02, axis=0)
    if (not np.array_equal(position_codes(reference[0]), position_codes(wire))
            or np.any(reference < model.lower_bounds)
            or np.any(reference > model.upper_bounds)
            or np.max(abs(reference - actual)) >= .06
            or np.max(abs(velocity)) >= .02
            or np.max(abs(acceleration)) >= .02):
        raise RuntimeError('Pre-transition failed the existing reference checks')

    path = output / 'reference.csv'
    np.savetxt(path, np.c_[times, reference], delimiter=',',
               header='time_s,q1,q2,q3,q4,q5,q6,q7', comments='')
    bound = dict(side='right', mode='open', execute=False, hold_seconds=0.,
                 reference_csv=str(path), log=str(output / 'motion.csv'),
                 expected_initial_actual=actual.tolist(), expected_retained_reference=wire)
    (output / 'bound.yaml').write_text(yaml.safe_dump({
        'cartesian_position_outer_loop': {'ros__parameters': bound}
    }))
    command_z = (model.forward(reference[-1])[2, 3] - model.forward(reference[0])[2, 3]) * 1000
    print(f'PREFLIGHT_PASS command_Z_change_mm={command_z:.3f}', flush=True)


if __name__ == '__main__':
    main()
