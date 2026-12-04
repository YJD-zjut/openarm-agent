#!/usr/bin/env python3
"""Capture one stationary ChArUco validation batch through the read-only bridge."""
import argparse
import base64
import json
import time
from pathlib import Path
from urllib.request import urlopen

import cv2
import numpy as np


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    dictionary = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_5X5_100)
    board = cv2.aruco.CharucoBoard((5, 7), .030, .022, dictionary)
    detector = cv2.aruco.CharucoDetector(board)
    rows = []
    seen = set()
    for _ in range(15):
        with urlopen('http://127.0.0.1:18765/observation/local_grounded', timeout=3) as response:
            data = json.load(response)
        image = data['image']
        grounding = data['grounding']
        stamp = image['received_unix_ns']
        if stamp in seen:
            time.sleep(.08)
            continue
        seen.add(stamp)
        frame = cv2.imdecode(np.frombuffer(base64.b64decode(image['data_base64']), np.uint8),
                             cv2.IMREAD_COLOR)
        corners, ids, _, marker_ids = detector.detectBoard(cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY))
        row = {
            'rgbd': grounding['rgbd'], 'camera_serial': image['camera_serial'],
            'joint_state': data['joint_state'], 'joint_rgb_skew_ms': grounding['joint_rgb_skew_ms'],
            'T_base_tcp': grounding['T_base_tcp'],
            'charuco_count': len(ids) if ids is not None else 0,
            'marker_count': len(marker_ids) if marker_ids is not None else 0,
            'T_camera_board': None,
        }
        if row['charuco_count'] >= 8 and row['T_base_tcp'] is not None:
            k = row['rgbd']['intrinsics']
            matrix = np.array([[k['fx'], 0, k['ppx']], [0, k['fy'], k['ppy']], [0, 0, 1.]])
            if not np.allclose(k['coeffs'], 0):
                raise ValueError('This board diagnostic expects the verified zero-distortion profile')
            obj, pixels = board.matchImagePoints(corners, ids)
            ok, rvec, tvec = cv2.solvePnP(obj, pixels, matrix, None)
            if ok:
                reproj = cv2.projectPoints(obj, rvec, tvec, matrix, None)[0]
                tx = np.eye(4)
                tx[:3, :3] = cv2.Rodrigues(rvec)[0]
                tx[:3, 3] = tvec.ravel()
                rms = float(np.sqrt(np.mean(np.sum((pixels - reproj) ** 2, axis=-1))))
                row.update(reprojection_rms_px=rms, T_camera_board=tx.tolist(),
                           corner_ids=ids.ravel().tolist(), corner_px=corners.reshape(-1, 2).tolist())
        index = len(rows)
        row['image_file'] = f'frame_{index:02}.jpg'
        (args.output / row['image_file']).write_bytes(base64.b64decode(image['data_base64']))
        rows.append(row)
        time.sleep(.09)
    (args.output / 'samples.json').write_text(json.dumps(rows, indent=2) + '\n')
    valid = [r for r in rows if r['T_camera_board'] is not None]
    print('frames', len(rows), 'valid', len(valid))
    if valid:
        print('corners', [r['charuco_count'] for r in valid])
        print('rms min/max px', min(r['reprojection_rms_px'] for r in valid),
              max(r['reprojection_rms_px'] for r in valid))
        xyz = np.array([np.array(r['T_camera_board'])[:3, 3] for r in valid])
        print('board translation span mm', np.ptp(xyz, axis=0) * 1000)
        q = np.array([r['joint_state']['position'] for r in valid])
        print('maximum joint span deg', np.rad2deg(np.ptp(q, axis=0)).max())
    else:
        print('corner counts', [r['charuco_count'] for r in rows])


if __name__ == '__main__':
    main()
