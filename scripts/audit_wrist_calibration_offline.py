#!/usr/bin/env python3
"""Replay recorded wrist calibration; no hardware access or parameter deployment."""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import cv2
import numpy as np
import yaml
from scipy.optimize import least_squares
from scipy.spatial.transform import Rotation
from scipy.stats import spearmanr

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from calibration.eye_in_hand_calibrator import EyeInHandCalibrator


def load_session(path):
    metadata = yaml.safe_load((path / 'metadata.yaml').read_text())
    samples = [json.loads(line) for line in (path / 'samples.jsonl').read_text().splitlines() if line.strip()]
    return metadata, samples


def fk(xml, joints):
    robot = ET.fromstring(xml)
    parents = {j.find('child').get('link'): j for j in robot.findall('joint')}
    chain, link = [], 'openarm_right_hand_tcp'
    while link != 'openarm_body_link0':
        joint = parents[link]
        chain.append(joint)
        link = joint.find('parent').get('link')
    result = np.tile(np.eye(4), (len(joints), 1, 1))
    for joint in reversed(chain):
        origin, transform = joint.find('origin'), np.eye(4)
        if origin is not None:
            transform[:3, 3] = np.fromstring(origin.get('xyz', '0 0 0'), sep=' ')
            transform[:3, :3] = Rotation.from_euler('xyz', np.fromstring(origin.get('rpy', '0 0 0'), sep=' ')).as_matrix()
        result = result @ transform
        if joint.get('type') != 'fixed':
            index = int(joint.get('name').removeprefix('openarm_right_joint')) - 1
            axis = np.fromstring(joint.find('axis').get('xyz'), sep=' ')
            motion = np.tile(np.eye(4), (len(joints), 1, 1))
            motion[:, :3, :3] = Rotation.from_rotvec(joints[:, index, None] * axis / np.linalg.norm(axis)).as_matrix()
            result = result @ motion
    return result


def errors(samples, X, Y):
    estimated = np.array([np.array(s['T_base_ee']['matrix']) @ X @ np.array(s['T_camera_target']['matrix']) for s in samples])
    delta = np.linalg.inv(Y) @ estimated
    xyz = estimated[:, :3, 3] - Y[:3, 3]
    position = np.linalg.norm(xyz, axis=1) * 1000
    angle = np.degrees(Rotation.from_matrix(delta[:, :3, :3]).magnitude())
    return position, angle, xyz * 1000


def metrics(position, angle):
    return {'count': len(position), 'mean_mm': float(np.mean(position)), 'max_mm': float(np.max(position)),
            'mean_deg': float(np.mean(angle)), 'max_deg': float(np.max(angle))}


def image_audit(path, metadata, samples):
    cfg, intr = metadata['charuco'], metadata['camera_intrinsics']
    board = cv2.aruco.CharucoBoard((cfg['squares_x'], cfg['squares_y']), cfg['square_length_m'],
                                  cfg['marker_length_m'], cv2.aruco.getPredefinedDictionary(getattr(cv2.aruco, cfg['dictionary'])))
    parameters = cv2.aruco.CharucoParameters()
    parameters.cameraMatrix = np.array(intr['camera_matrix'])
    parameters.distCoeffs = np.array(intr['dist_coeffs'])
    detector = cv2.aruco.CharucoDetector(board, parameters)
    rows, convention = [], None
    for sample in samples:
        image = cv2.imread(str(path / sample['rgb_path']))
        if image is None:
            raise FileNotFoundError(path / sample['rgb_path'])
        corners, ids, _, _ = detector.detectBoard(image)
        if ids is None:
            rows.append({'id': sample['sample_id'], 'detected': False})
            continue
        points = board.getChessboardCorners()[ids.ravel()].copy()
        B = np.array(sample['T_camera_target']['matrix'])
        rvec = cv2.Rodrigues(B[:3, :3])[0]
        candidates = {}
        # Old recordings use an upward board Y axis; modern OpenCV uses downward Y.
        for name in ('modern_y_down', 'recorded_y_up'):
            obj = points.copy()
            if name == 'recorded_y_up':
                obj[:, 1] = cfg['squares_y'] * cfg['square_length_m'] - obj[:, 1]
            projected = cv2.projectPoints(obj, rvec, B[:3, 3], parameters.cameraMatrix, parameters.distCoeffs)[0]
            candidates[name] = float(np.sqrt(np.mean(np.sum((projected.reshape(-1, 2) - corners.reshape(-1, 2)) ** 2, axis=1))))
        if convention is None:
            convention = min(candidates, key=candidates.get)
        rows.append({'id': sample['sample_id'], 'detected': True, 'corners': len(ids),
                     'saved_pose_reprojection_rms_px': candidates[convention]})
    values = [r['saved_pose_reprojection_rms_px'] for r in rows if r['detected']]
    return {'coordinate_convention': convention, 'detected_count': len(values),
            'median_rms_px': float(np.median(values)), 'max_rms_px': float(max(values)), 'samples': rows}


def weighted_fit(samples, initial_X, initial_Y):
    pack, unpack = EyeInHandCalibrator._pack_parameters, EyeInHandCalibrator._unpack_parameters
    A = np.array([s['T_base_ee']['matrix'] for s in samples])
    B = np.array([s['T_camera_target']['matrix'] for s in samples])

    def residual(x):
        X, Y = unpack(x)
        estimate = A @ X @ B
        dp = (estimate[:, :3, 3] - Y[:3, 3]) / 0.005
        dr = Rotation.from_matrix(Y[:3, :3].T @ estimate[:, :3, :3]).as_rotvec() / np.deg2rad(1)
        return np.c_[dp, dr].ravel()

    fit = least_squares(residual, pack(initial_X, initial_Y), max_nfev=400)
    if not fit.success:
        raise RuntimeError(fit.message)
    return unpack(fit.x)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=ROOT / 'logs/20261014_wrist_offline_audit.json')
    args = parser.parse_args()
    base = ROOT / 'raw_data/calibration/eye_in_hand'
    paths = [base / 'right_wrist_216322071123_session_002', base / 'right_wrist_216322071123_validation_001']
    datasets = [load_session(p) for p in paths]
    train, test = datasets[0][1], datasets[1][1]
    cfg = yaml.safe_load((ROOT / 'config/calibration/right_wrist_216322071123_session002_full_candidate.yaml').read_text())['calibration']
    X, Y = np.array(cfg['T_ee_camera']['matrix']), np.array(cfg['T_base_target']['matrix'])
    all_samples = train + test
    q = np.array([[s['pose_source']['live_state_joints_rad'][f'joint_{i}'] for i in range(1, 8)] for s in all_samples])
    recorded = np.array([s['T_base_ee']['matrix'] for s in all_samples])
    models = {name: (ROOT / 'generated' / filename).read_bytes() for name, filename in
              [('stock', 'v10_bimanual_stock_gravity.urdf'), ('gravity_payload', 'v10_bimanual_stock_d435_gravity_candidate.urdf')]}
    models['collector_xacro'] = subprocess.check_output(['/opt/ros/humble/bin/xacro',
        '/home/yjd/openarm_ws/src/openarm_description/urdf/robot/v10.urdf.xacro', 'bimanual:=true'], timeout=30)
    report = {'offline_only': True, 'deployed': False, 'camera_serial': datasets[0][0]['session']['camera_serial'], 'models': {},
              'runtime': {'python': sys.version, 'opencv': cv2.__version__, 'numpy': np.__version__},
              'source_sha256': {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest()
                  for folder in paths for p in (folder / 'metadata.yaml', folder / 'samples.jsonl')},
              'state_recording': {'writer_interval_ms_from_source': 100, 'state_timestamp_resolution_s': 1,
                  'precise_image_state_pairing_reconstructable': False}}
    for name, xml in models.items():
        computed = fk(xml, q)
        report['models'][name] = {'max_matrix_element_difference': float(np.max(np.abs(computed - recorded))),
                                 'max_position_difference_mm': float(np.max(np.linalg.norm(computed[:, :3, 3] - recorded[:, :3, 3], axis=1)) * 1000)}
    print('MODEL_CHECK', json.dumps(report['models']), flush=True)
    report['image_audit'] = {p.name: image_audit(p, meta, s) for p, (meta, s) in zip(paths, datasets)}
    print('IMAGE_CHECK', json.dumps({k: {a: v[a] for a in ('coordinate_convention', 'detected_count', 'median_rms_px', 'max_rms_px')} for k, v in report['image_audit'].items()}), flush=True)
    report['candidate'] = {'train': metrics(*errors(train, X, Y)[:2]),
                           'validation_first5': metrics(*errors(test[:5], X, Y)[:2]),
                           'validation_all8': metrics(*errors(test, X, Y)[:2])}
    _, _, xyz = errors(train, X, Y)
    report['joint_correlations'] = []
    for i in range(7):
        report['joint_correlations'].append({'joint': i + 1, 'xyz_error_spearman':
            [float(spearmanr(q[:len(train), i], xyz[:, j]).statistic) for j in range(3)]})
    static_estimates = [np.array(s['T_base_ee']['matrix']) @ X @ np.array(s['T_camera_target']['matrix']) for s in test[5:8]]
    static_delta = np.linalg.inv(static_estimates[0]) @ np.array(static_estimates)
    report['static_repeat'] = {'max_position_mm': float(np.max(np.linalg.norm(static_delta[:, :3, 3], axis=1)) * 1000),
                               'max_rotation_deg': float(np.max(np.degrees(Rotation.from_matrix(static_delta[:, :3, :3]).magnitude())))}
    wX, wY = weighted_fit(train, X, Y)
    report['weighted_transform_only_diagnostic'] = {'translation_scale_m': 0.005, 'rotation_scale_deg': 1,
        'train': metrics(*errors(train, wX, wY)[:2]), 'validation_first5': metrics(*errors(test[:5], wX, wY)[:2]),
        'transform_change_mm': float(np.linalg.norm(wX[:3, 3] - X[:3, 3]) * 1000),
        'transform_change_deg': float(np.degrees(Rotation.from_matrix(X[:3, :3].T @ wX[:3, :3]).magnitude()))}
    report['limitations'] = ['Validation first five are distinct poses; last three are repeated static observations.',
        'Joint correlations do not identify a defective joint or a correct encoder offset.',
        'Model agreement verifies software consistency, not physical kinematic accuracy.',
        'Small reprojection error does not independently verify board metric dimensions, rigidity or camera intrinsics.',
        'Recorded state timestamps have one-second resolution; precise image/state synchronization cannot be reconstructed.',
        'Validation sample five is 72 mm / 16.7 degrees from sample one; it is not a same-pose return test.',
        'Weighted fit is an offline sensitivity diagnostic; no calibration or motor setting is deployed.']
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + '\n')
    print('RESULT', json.dumps({k: report[k] for k in ('candidate', 'static_repeat', 'joint_correlations', 'weighted_transform_only_diagnostic')}), flush=True)
    print('REPORT', args.output)


if __name__ == '__main__':
    main()
