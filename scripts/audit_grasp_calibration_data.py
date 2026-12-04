#!/usr/bin/env python3
"""Offline provenance and fixed-zero replay audit; never deploys parameters."""
import importlib.util
import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import yaml

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('zero_diagnostic', ROOT / 'scripts/diagnose_joint_zero_offsets.py')
diagnostic = importlib.util.module_from_spec(spec)
spec.loader.exec_module(diagnostic)


def load_session(name):
    directory = ROOT / 'raw_data/calibration/eye_to_hand' / name
    rows = [json.loads(line) for line in (directory / 'samples.jsonl').read_text().splitlines() if line.strip()]
    joints = np.array([[r['pose_source']['live_state_joints_rad'][f'joint_{i}']
                        for i in range(1, 8)] for r in rows])
    board = np.array([r['T_camera_target']['matrix'] for r in rows])
    return rows, joints, board


def metrics(position, rotation):
    return {'count': len(position), 'mean_position_mm': float(position.mean()),
            'max_position_mm': float(position.max()),
            'mean_rotation_deg': float(rotation.mean()), 'max_rotation_deg': float(rotation.max())}


def main():
    sessions = []
    for path in sorted((ROOT / 'raw_data/calibration/eye_to_hand').glob('*/samples.jsonl')):
        rows = [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
        metadata = yaml.safe_load(path.with_name('metadata.yaml').read_text())['session']
        sessions.append({'session': path.parent.name, 'samples': len(rows),
                         'camera': metadata.get('camera_name'),
                         'has_raw_joints': sum('live_state_joints_rad' in r.get('pose_source', {}) for r in rows),
                         'missing_rgb': sum(not (path.parent / r['rgb_path']).exists() for r in rows),
                         'missing_depth': sum(not (path.parent / r['depth_path']).exists() for r in rows),
                         'first_timestamp_utc': datetime.fromtimestamp(rows[0]['timestamp'], timezone.utc).isoformat() if rows else None})
    offsets = np.zeros(7)
    provenance = []
    for name in ('20261013_j5_auto_session004', '20261013_wrist_auto_session009', '20261013_j4_zero_session013'):
        log = json.loads((ROOT / 'logs' / (name + '.json')).read_text())
        for joint, result in log['results'].items():
            if result.get('motor_zero_written'):
                offsets[int(joint[1:]) - 1] = -result['encoder_zero_rad']
                provenance.append({'joint': joint, 'log': name, 'old_to_new_additive_rad': -result['encoder_zero_rad']})
    fk = diagnostic.BatchFK(ROOT / 'generated/v10_bimanual_stock_gravity.urdf')
    calibration = yaml.safe_load((ROOT / 'config/calibration/chest_d415_eye_to_hand_20261008_session004_candidate.yaml').read_text())
    camera = np.array(calibration['calibration']['T_base_camera']['matrix'])
    rows, train_q, train_board = load_session('chest_d415_session_004')
    _, test_q, test_board = load_session('chest_d415_holdout_001')
    stored = np.array([r['T_base_ee']['matrix'] for r in rows])
    replay = []
    for label, shift in [('prezero_model', np.zeros(7)), ('recorded_mechanical_zero_remap', offsets)]:
        fitted, fitted_offsets = diagnostic.fit_model(fk, train_q + shift, train_board,
                                                       camera, np.arange(len(train_q)), [])
        tp, tr = diagnostic.evaluate(fk, train_q + shift, train_board, fitted, fitted_offsets)
        vp, vr = diagnostic.evaluate(fk, test_q + shift, test_board, fitted, fitted_offsets)
        replay.append({'case': label, 'converged': bool(fitted.success),
                       'train': metrics(tp, tr), 'heldout': metrics(vp, vr)})
    paths = [ROOT / 'logs' / (name + '.json') for name in (
        '20261012_board_remount_static', '20261012_board_remount_pose02',
        '20261012_board_remount_pose03', '20261012_board_remount_return04',
        '20261012_board_wrist_test05', '20261012_board_wrist_test06', '20261012_board_wrist_test07')]
    names, q, board = diagnostic.load_observations(paths)
    remount = []
    for label, shift in [('prezero_model', np.zeros(7)), ('recorded_mechanical_zero_remap', offsets)]:
        errors = []
        for held in range(len(q)):
            indices = np.array([i for i in range(len(q)) if i != held])
            fitted, fitted_offsets = diagnostic.fit_model(fk, q + shift, board, camera, indices, [])
            dp, dr = diagnostic.evaluate(fk, q[held:held+1] + shift, board[held:held+1], fitted, fitted_offsets)
            errors.append({'pose': names[held], 'position_mm': float(dp[0]),
                           'rotation_deg': float(dr[0]), 'converged': bool(fitted.success)})
        remount.append({'case': label, 'leave_one_out': errors,
                        'summary': metrics(np.array([e['position_mm'] for e in errors]),
                                           np.array([e['rotation_deg'] for e in errors]))})
    report = {'offline_only': True, 'deployed': False,
              'sessions': sessions, 'zero_remap_provenance': provenance,
              'zero_remap_deg': np.degrees(offsets).tolist(),
              'stored_vs_prezero_fk_max_element_error': float(np.max(np.abs(stored - fk(train_q)))),
              'historical_train30_test8': replay, 'remounted_board7': remount,
              'assumptions': ['Same camera mounting during each batch',
                              'Same rigid board attachment for train and associated holdout',
                              'No unrecorded encoder reset between acquisition and logged zero writes'],
              'limitations': ['Refits camera and board transforms; not an independently measured camera pose',
                              'Mechanical stop repeatability does not establish CAD zero accuracy',
                              'J1 offset is confounded with camera extrinsic; J7 offset with board mount',
                              'Old board mounting does not locate current stock-gripper contact center',
                              'No independent post-zero board observations available in audited batches']}
    output = ROOT / 'logs/20261013_grasp_calibration_data_audit.json'
    output.write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps({k: report[k] for k in ('zero_remap_deg', 'stored_vs_prezero_fk_max_element_error',
                                           'historical_train30_test8')}, indent=2))
    print('remount_summaries', [(r['case'], r['summary']) for r in remount])
    print('report', output)


if __name__ == '__main__':
    main()
