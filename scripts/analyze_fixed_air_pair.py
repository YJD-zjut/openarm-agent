#!/usr/bin/env python3
"""Offline signed forward/return joint response and FK sensitivity."""
import argparse
import hashlib
import json
import math
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]


def jacobian_xyz(kin, q, step=1e-5):
    q = np.asarray(q, dtype=float)
    columns = []
    for j in range(7):
        plus, minus = q.copy(), q.copy()
        plus[j] += step
        minus[j] -= step
        columns.append((kin.forward(plus)[:3, 3] - kin.forward(minus)[:3, 3])/(2*step))
    return np.asarray(columns).T


def phase_samples(report):
    moving = [row for row in report['snapshots'] if row['phase'] == 'motion']
    held = [row for row in report['snapshots'] if row['phase'] == 'post_publish']
    if len(moving) < 2 or len(held) < 2 or not report['observation_drift']['sufficient_observation']:
        raise ValueError('Both motion and sufficient endpoint hold are required')
    return moving[0], held[-1]


def response(first, last, min_reference_deg=.5):
    result = []
    for j in range(7):
        ref = math.degrees(last['command_rad'][j] - first['command_rad'][j])
        actual = math.degrees(last['actual_rad'][j] - first['actual_rad'][j])
        result.append({'joint': j+1, 'reference_change_deg': ref, 'actual_change_deg': actual,
                       'increment_error_deg': actual-ref,
                       'response_ratio': actual/ref if abs(ref) >= min_reference_deg else None,
                       'ratio_available': abs(ref) >= min_reference_deg})
    return result


def decompose_actual_fk_residual(kin, first, last):
    q0, q1 = np.asarray(first['actual_rad']), np.asarray(last['actual_rad'])
    exact = (kin.forward(q1)[:3, 3] - kin.forward(q0)[:3, 3])*1000
    sensitivity = jacobian_xyz(kin, (q0+q1)/2)
    contribution = sensitivity * (q1-q0)[None,:] * 1000
    return {'exact_actual_xyz_residual_mm': exact.tolist(),
            'joint_local_contribution_xyz_mm': contribution.T.tolist(),
            'linearization_remainder_xyz_mm': (exact-contribution.sum(axis=1)).tolist(),
            'warning': 'Local FK sensitivity partitions model displacement, not physical error causation; joint contributions can cancel.'}


def decompose_increment_error(kin, first, last):
    a0, a1 = np.asarray(first['actual_rad']), np.asarray(last['actual_rad'])
    r0, r1 = np.asarray(first['command_rad']), np.asarray(last['command_rad'])
    actual_delta = kin.forward(a1)[:3,3]-kin.forward(a0)[:3,3]
    reference_delta = kin.forward(r1)[:3,3]-kin.forward(r0)[:3,3]
    exact = (actual_delta-reference_delta)*1000
    actual_terms = jacobian_xyz(kin,(a0+a1)/2)*(a1-a0)[None,:]
    reference_terms = jacobian_xyz(kin,(r0+r1)/2)*(r1-r0)[None,:]
    contribution = (actual_terms-reference_terms)*1000
    return {'exact_actual_minus_reference_increment_xyz_mm': exact.tolist(),
            'joint_local_contribution_xyz_mm': contribution.T.tolist(),
            'linearization_remainder_xyz_mm': (exact-contribution.sum(axis=1)).tolist(),
            'warning': 'Midpoint Jacobian decomposition is model-local and order-dependent; it does not identify a hardware root cause.'}


def analyze(forward, returned, kin):
    f0, f1 = phase_samples(forward)
    r0, r1 = phase_samples(returned)
    if r0['t'] <= f1['t']:
        raise ValueError('Return capture does not follow forward capture on the same monotonic clock')
    forward_rows, reverse_rows = response(f0, f1), response(r0, r1)
    return {'offline_only': True, 'forward': forward_rows, 'return': reverse_rows,
            'forward_increment_error': decompose_increment_error(kin, f0, f1),
            'return_increment_error': decompose_increment_error(kin, r0, r1),
            'roundtrip': decompose_actual_fk_residual(kin, f0, r1),
            'reference_roundtrip_joint_deg': [math.degrees(b-a) for a,b in zip(f0['command_rad'],r1['command_rad'])],
            'actual_roundtrip_joint_deg': [math.degrees(b-a) for a,b in zip(f0['actual_rad'],r1['actual_rad'])],
            'limitations': 'Two directions in one pose range, one repetition each. Ratios are descriptive; no causal gain conclusion or physical TCP measurement.'}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('forward', type=Path)
    p.add_argument('returned', type=Path)
    p.add_argument('--urdf', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    args = p.parse_args()
    sys.path.insert(0, str(ROOT/'src'))
    from controllers.serial_chain_kinematics import SerialChainKinematics
    kin = SerialChainKinematics.from_urdf_file(args.urdf, 'right')
    f, r = json.loads(args.forward.read_text()), json.loads(args.returned.read_text())
    if f['urdf_sha256'] != r['urdf_sha256'] or f['urdf_sha256'] != hashlib.sha256(args.urdf.read_bytes()).hexdigest():
        raise ValueError('FK model differs between captures')
    report = analyze(f, r, kin)
    report.update({'forward_analysis': str(args.forward), 'return_analysis': str(args.returned),
                   'forward_capture_sha256': f['source_sha256'], 'return_capture_sha256': r['source_sha256'],
                   'urdf_sha256': f['urdf_sha256']})
    with args.output.open('x') as out:
        json.dump(report, out, indent=2, allow_nan=False)
    print(json.dumps({k:v for k,v in report.items() if k not in ('forward','return')}, indent=2))


if __name__ == '__main__':
    main()
