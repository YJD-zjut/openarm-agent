#!/usr/bin/env python3
"""Generate an inactive right-hand payload model; never control hardware."""
import argparse
import copy
import hashlib
import json
import math
from pathlib import Path
import xml.etree.ElementTree as ET

import numpy as np
from scipy.spatial.transform import Rotation
import yaml

ROOT = Path(__file__).resolve().parents[1]


def parallel_axis(vector):
    return np.dot(vector, vector) * np.eye(3) - np.outer(vector, vector)


def add_right_payload(root, mass, center):
    center = np.asarray(center, dtype=float)
    if not math.isfinite(mass) or not 0 < mass <= .5:
        raise ValueError('Payload mass must be positive and at most 0.5 kg')
    if center.shape != (3,) or not np.isfinite(center).all() or np.linalg.norm(center) > .3:
        raise ValueError('Payload center must be finite XYZ within 0.3 m of hand origin')
    result = copy.deepcopy(root)
    inertial = result.find("./link[@name='openarm_right_hand']/inertial")
    if inertial is None:
        raise ValueError('Right-hand inertial missing')
    origin = inertial.find('origin')
    tensor = inertial.find('inertia')
    base_mass = float(inertial.find('mass').get('value'))
    if not math.isfinite(base_mass) or base_mass <= 0:
        raise ValueError('Invalid baseline mass')
    base_center = np.fromstring(origin.get('xyz'), sep=' ')
    rpy = np.fromstring(origin.get('rpy', '0 0 0'), sep=' ')
    rotation = Rotation.from_euler('xyz', rpy).as_matrix()
    values = {k: float(tensor.get(k)) for k in ('ixx', 'ixy', 'ixz', 'iyy', 'iyz', 'izz')}
    old_i = np.array([[values['ixx'], values['ixy'], values['ixz']],
                      [values['ixy'], values['iyy'], values['iyz']],
                      [values['ixz'], values['iyz'], values['izz']]])
    combined_mass = base_mass + mass
    combined_center = (base_mass * base_center + mass * center) / combined_mass
    # Fold a point payload into the terminal link; the gravity solver excludes branches.
    new_i = rotation @ old_i @ rotation.T
    new_i += base_mass * parallel_axis(base_center - combined_center)
    new_i += mass * parallel_axis(center - combined_center)
    new_i = rotation.T @ new_i @ rotation
    inertial.find('mass').set('value', f'{combined_mass:.12f}')
    origin.set('xyz', ' '.join(f'{v:.12f}' for v in combined_center))
    for key, i, j in [('ixx', 0, 0), ('ixy', 0, 1), ('ixz', 0, 2),
                      ('iyy', 1, 1), ('iyz', 1, 2), ('izz', 2, 2)]:
        tensor.set(key, f'{new_i[i, j]:.12f}')
    return result, {'baseline_mass_kg': base_mass, 'payload_mass_kg': mass,
                    'payload_center_in_hand_m': center.tolist(),
                    'combined_mass_kg': combined_mass,
                    'combined_center_in_hand_m': combined_center.tolist()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', type=Path, default=ROOT / 'config/right_wrist_payload_candidate.yaml')
    args = parser.parse_args()
    cfg = yaml.safe_load(args.config.read_text())['right_wrist_payload']
    if cfg['parent_link'] != 'openarm_right_hand' or cfg['center_frame'] != 'openarm_right_hand':
        raise ValueError('Only payload expressed in right-hand frame is supported')
    source = ROOT / cfg['baseline_urdf']
    output = ROOT / cfg['output_urdf']
    if source.resolve() == output.resolve() or output.exists():
        raise ValueError('Refusing to overwrite baseline or existing candidate')
    source_bytes = source.read_bytes()
    root = ET.fromstring(source_bytes)
    updated, summary = add_right_payload(root, float(cfg['mass_kg']), cfg['center_of_mass_m'])
    output.parent.mkdir(parents=True, exist_ok=True)
    ET.ElementTree(updated).write(output, encoding='utf-8', xml_declaration=True)
    report = {'candidate_only': True, 'deployed': False, 'robot_commands_sent': False,
              'baseline_sha256': hashlib.sha256(source_bytes).hexdigest(),
              'source': str(source), 'output': str(output), 'configuration': cfg, **summary,
              'limitation': 'Point-mass gravity model only; payload rotational inertia and collision geometry are not modeled.'}
    (ROOT / 'logs/20261013_right_wrist_payload_candidate.json').write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
