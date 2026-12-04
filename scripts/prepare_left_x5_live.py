"""Bind a Cartesian X5 reference to stable live feedback; do not publish motion."""
import argparse
import csv
import json
from pathlib import Path

import numpy as np
import yaml

from capture_left_cartesian_anchor import capture
from j4_terminal_test import ROOT, position_codes
from local_x5_reference import SerialChainKinematics, position_ik


def bind(previous, output, feedback, axis='x'):
    with (previous / 'motion.csv').open() as stream:
        last = list(csv.DictReader(stream))[-1]
    def vector(name):
        return np.array([float(last[f'{name}{joint}']) for joint in range(1, 8)])

    config = yaml.safe_load((previous / 'bound.yaml').read_text())
    params = config['cartesian_position_outer_loop']['ros__parameters']
    assert params['side'] == 'left' and params['mode'] == 'closed'
    q, correction, velocity = map(vector, ('q_ref', 'correction', 'dq_filtered'))
    wire = feedback['wire_rad']
    actual = np.array(feedback['actual_rad'])
    damping = params.get('velocity_damping_s', .06)
    if not np.array_equal(position_codes(q + correction - damping * velocity), position_codes(wire)):
        raise RuntimeError('Last compensation state does not reconstruct live CAN reference')

    model = SerialChainKinematics.from_urdf_file(ROOT / 'generated/v10_bimanual_stock_gravity.urdf', 'left')
    anchor = model.forward(actual)[:3, 3]
    offset = np.zeros(3)
    offset['xy'.index(axis)] = .005
    goal = position_ik(model, q, anchor + offset)
    back = position_ik(model, goal, anchor)
    t = np.linspace(0, 22, 1101)
    def blend(start):
        u = np.clip((t - start) / 4, 0, 1)
        return (u**3 * (10 + u * (-15 + 6*u)))[:, None]
    path = q + blend(2)*(goal-q) + blend(12)*(back-goal)
    if (not np.all(path >= model.lower_bounds) or not np.all(path <= model.upper_bounds)
            or np.max(abs(np.gradient(path, .02, axis=0))) >= .02
            or np.max(abs(path + correction - damping * velocity - actual)) >= .06):
        raise RuntimeError('Reanchored reference failed joint, velocity or tracking envelope check')

    ref = output / 'reference.csv'
    np.savetxt(ref, np.c_[t, path], delimiter=',', header='time_s,q1,q2,q3,q4,q5,q6,q7', comments='')
    params.update(execute=False, seed_first_command=True, reference_csv=str(ref.resolve()),
                  log=str((output / 'motion.csv').resolve()), expected_initial_actual=actual.tolist(),
                  expected_retained_reference=wire, initial_correction_rad=correction.tolist(),
                  initial_filtered_velocity_rad_s=velocity.tolist())
    (output / 'bound.yaml').write_text(yaml.safe_dump(config))
    (output / 'anchor.json').write_text(json.dumps(anchor.tolist()))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('previous', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--axis', choices=['x', 'y'], default='x')
    args = parser.parse_args()
    args.output.mkdir()
    bind(args.previous, args.output, capture(args.output / 'anchor_receiver'), args.axis)
