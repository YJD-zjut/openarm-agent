#!/usr/bin/env python3
"""Generate an inactive URDF candidate from measured J5 stop midpoint."""
from __future__ import annotations

import argparse
import json
import math
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np
from scipy.spatial.transform import Rotation


def prepare(source: Path, output: Path, measurement: Path) -> dict:
    if source.resolve() == output.resolve():
        raise ValueError('Candidate must not overwrite the source model')
    data = json.loads(measurement.read_text())
    ends = np.asarray(data['operator_reported_endpoints_deg'], dtype=float)
    if ends.shape != (2,) or not np.isfinite(ends).all():
        raise ValueError('Expected two finite J5 stop readings')
    if abs(float(np.diff(np.sort(ends))[0]) - 180) > 5:
        raise ValueError('Measured span differs too far from nominal 180 degrees')
    offset = -float(ends.mean())
    if abs(offset) > 15:
        raise ValueError('Offset is too large for this candidate generator')
    tree = ET.parse(source)
    root = tree.getroot()
    joint = root.find("joint[@name='openarm_right_joint5']")
    if joint is None or joint.get('type') != 'revolute':
        raise ValueError('Right J5 revolute joint unavailable')
    axis = np.fromstring(joint.find('axis').get('xyz'), sep=' ')
    axis /= np.linalg.norm(axis)
    origin = joint.find('origin')
    old_rpy = np.fromstring(origin.get('rpy', '0 0 0'), sep=' ')
    if np.linalg.norm(old_rpy) > 1e-8:
        raise ValueError('Expected original uncorrected J5 origin; refusing to double-correct')
    correction = Rotation.from_rotvec(axis * math.radians(offset))
    rpy = (Rotation.from_euler('xyz', old_rpy) * correction).as_euler('xyz')
    origin.set('rpy', ' '.join(f'{v:.12g}' for v in rpy))
    limit = joint.find('limit')
    old_limits = [float(limit.get('lower')), float(limit.get('upper'))]
    for key, value in zip(('lower', 'upper'), old_limits):
        limit.set(key, f'{value - math.radians(offset):.12g}')
    root.insert(0, ET.Comment(
        ' INACTIVE DIAGNOSTIC CANDIDATE: J5 stop-midpoint assumption; '
        'q_model = q_encoder + %.6f degrees; not a motor-zero write. ' % offset
    ))
    output.parent.mkdir(parents=True, exist_ok=True)
    tree.write(output, encoding='utf-8', xml_declaration=True)
    report = {
        'candidate_only': True, 'deployed': False, 'motor_zero_written': False,
        'joint': 'openarm_right_joint5', 'additive_model_offset_deg': offset,
        'source': str(source), 'output': str(output), 'measurement': str(measurement),
        'assumption': 'Reported mechanical stops symmetric about true joint zero',
        'encoder_joint_limits_rad': [v - math.radians(offset) for v in old_limits],
    }
    output.with_suffix('.json').write_text(json.dumps(report, indent=2) + '\n')
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--measurement', type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(prepare(args.source, args.output, args.measurement)))


if __name__ == '__main__':
    main()
