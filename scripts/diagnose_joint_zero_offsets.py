#!/usr/bin/env python3
"""Offline joint-zero hypotheses. Never writes calibration or motor parameters."""
from __future__ import annotations

import argparse
import json
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np
import yaml
from scipy.optimize import least_squares
from scipy.spatial.transform import Rotation


class BatchFK:
    def __init__(self, urdf: Path):
        robot = ET.parse(urdf).getroot()
        parents = {j.find('child').get('link'): j for j in robot.findall('joint')}
        chain = []
        link = 'openarm_right_hand'
        while link != 'openarm_body_link0':
            joint = parents[link]
            chain.append(joint)
            link = joint.find('parent').get('link')
        self.chain = []
        for joint in reversed(chain):
            origin = joint.find('origin')
            T = np.eye(4)
            if origin is not None:
                T[:3, 3] = np.fromstring(origin.get('xyz', '0 0 0'), sep=' ')
                T[:3, :3] = Rotation.from_euler(
                    'xyz', np.fromstring(origin.get('rpy', '0 0 0'), sep=' ')
                ).as_matrix()
            name = joint.get('name')
            index = None
            axis = None
            if joint.get('type') != 'fixed':
                if name not in [f'openarm_right_joint{i}' for i in range(1, 8)]:
                    raise ValueError(f'Unexpected moving joint: {name}')
                index = int(name.removeprefix('openarm_right_joint')) - 1
                axis = np.fromstring(joint.find('axis').get('xyz'), sep=' ')
                axis /= np.linalg.norm(axis)
            self.chain.append((T, index, axis))

    def __call__(self, q, offsets=None):
        q = np.asarray(q, dtype=float)
        if q.ndim != 2 or q.shape[1] != 7 or not np.isfinite(q).all():
            raise ValueError('Expected finite N by 7 joint positions')
        q = q + (np.zeros(7) if offsets is None else np.asarray(offsets))
        result = np.tile(np.eye(4), (len(q), 1, 1))
        for origin, index, axis in self.chain:
            result = result @ origin
            if index is not None:
                motion = np.tile(np.eye(4), (len(q), 1, 1))
                motion[:, :3, :3] = Rotation.from_rotvec(q[:, index, None] * axis).as_matrix()
                result = result @ motion
        return result


def transform(parameters):
    T = np.eye(4)
    T[:3, 3] = parameters[:3]
    T[:3, :3] = Rotation.from_rotvec(parameters[3:6]).as_matrix()
    return T


def pack(T):
    return np.r_[T[:3, 3], Rotation.from_matrix(T[:3, :3]).as_rotvec()]


def mean_pose(poses):
    T = np.eye(4)
    T[:3, 3] = poses[:, :3, 3].mean(axis=0)
    T[:3, :3] = Rotation.from_matrix(poses[:, :3, :3]).mean().as_matrix()
    return T


def load_observations(paths):
    names, joints, poses = [], [], []
    for path in paths:
        row = json.loads(path.read_text())
        names.append(path.stem)
        joints.append([row['joint_state'][f'openarm_right_joint{i}'] for i in range(1, 8)])
        poses.append(mean_pose(np.array([o['T_camera_target'] for o in row['observations']])))
    return names, np.array(joints), np.array(poses)


def fit_model(fk, joints, observations, initial_camera, indices, active_offsets):
    # Base-joint zero is confounded with camera pose; final-joint zero with
    # board mounting. Fix both gauges rather than report arbitrary estimates.
    if any(i not in range(1, 6) for i in active_offsets):
        raise ValueError('Only internal J2-J6 offsets are identifiable candidates here')
    q = joints[indices]
    B = observations[indices]
    inferred_mounts = np.linalg.inv(fk(q)) @ initial_camera @ B
    x0 = np.r_[pack(initial_camera), pack(mean_pose(inferred_mounts)),
               np.zeros(len(active_offsets))]
    lower = np.r_[np.full(12, -np.inf), np.full(len(active_offsets), -np.deg2rad(25))]
    upper = np.r_[np.full(12, np.inf), np.full(len(active_offsets), np.deg2rad(25))]

    def residual(x):
        offsets = np.zeros(7)
        offsets[list(active_offsets)] = x[12:]
        lhs = transform(x[:6]) @ B
        rhs = fk(q, offsets) @ transform(x[6:12])
        dp = (rhs[:, :3, 3] - lhs[:, :3, 3]) / .005
        dr = Rotation.from_matrix(
            lhs[:, :3, :3].transpose(0, 2, 1) @ rhs[:, :3, :3]
        ).as_rotvec() / np.deg2rad(1)
        return np.c_[dp, dr].ravel()

    result = least_squares(residual, x0, bounds=(lower, upper), max_nfev=250,
                           ftol=1e-9, xtol=1e-9, gtol=1e-9)
    offsets = np.zeros(7)
    offsets[list(active_offsets)] = result.x[12:]
    return result, offsets


def evaluate(fk, joints, observations, result, offsets):
    lhs = transform(result.x[:6]) @ observations
    rhs = fk(joints, offsets) @ transform(result.x[6:12])
    dp = np.linalg.norm(rhs[:, :3, 3] - lhs[:, :3, 3], axis=1) * 1000
    dr = np.rad2deg(Rotation.from_matrix(
        lhs[:, :3, :3].transpose(0, 2, 1) @ rhs[:, :3, :3]
    ).magnitude())
    return dp, dr


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--observations', type=Path, nargs='+', required=True)
    parser.add_argument('--urdf', type=Path, required=True)
    parser.add_argument('--calibration', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    names, joints, observations = load_observations(args.observations)
    if len(names) < 6:
        parser.error('At least six distinct captured poses are required')
    cal = yaml.safe_load(args.calibration.read_text())
    X = np.array(cal['calibration']['T_base_camera']['matrix'])
    fk = BatchFK(args.urdf)
    summaries = []
    hypotheses = [('no_offset', [])] + [(f'J{i+1}_only', [i]) for i in range(1, 6)]
    hypotheses.append(('J2_J6_joint_fit', list(range(1, 6))))
    for name, active in hypotheses:
        result, offsets = fit_model(fk, joints, observations, X, np.arange(len(names)), active)
        dp, dr = evaluate(fk, joints, observations, result, offsets)
        heldout = []
        for held in range(len(names)):
            train = np.array([i for i in range(len(names)) if i != held])
            f, o = fit_model(fk, joints, observations, X, train, active)
            p, r = evaluate(fk, joints[held:held+1], observations[held:held+1], f, o)
            heldout.append({'pose': names[held], 'position_mm': float(p[0]),
                            'rotation_deg': float(r[0]), 'converged': bool(f.success),
                            'offsets_deg': np.rad2deg(o).tolist()})
        summary = {'hypothesis': name, 'converged': bool(result.success),
                   'offsets_deg': np.rad2deg(offsets).tolist(),
                   'at_offset_bound': bool(np.any(np.abs(np.rad2deg(offsets)) > 24.9)),
                   'train_position_mean_mm': float(dp.mean()),
                   'train_rotation_mean_deg': float(dr.mean()),
                   'heldout_position_mean_mm': float(np.mean([h['position_mm'] for h in heldout])),
                   'heldout_position_max_mm': float(max(h['position_mm'] for h in heldout)),
                   'heldout_rotation_mean_deg': float(np.mean([h['rotation_deg'] for h in heldout])),
                   'heldout_rotation_max_deg': float(max(h['rotation_deg'] for h in heldout)),
                   'heldout': heldout}
        summaries.append(summary)
        print(json.dumps({k:v for k,v in summary.items() if k != 'heldout'}), flush=True)
    report = {'diagnostic_only': True, 'robot_parameters_modified': False,
              'offset_convention': 'q_model = q_measured + offset',
              'fixed_gauges': ['J1 confounded with camera transform',
                               'J7 confounded with board mounting transform'],
              'position_residual_scale_m': .005, 'rotation_residual_scale_deg': 1,
              'assumption': 'Board rigidly attached throughout all captured poses',
              'caveat': 'Limited poses and systematic vision errors can confound estimates; '
                        'hypotheses are not verified motor-zero corrections.',
              'hypotheses': summaries}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + '\n')


if __name__ == '__main__':
    main()
