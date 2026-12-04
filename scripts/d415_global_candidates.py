"""Provisional D415 red-cube centers from aligned RGB-D and a measured table plane."""
import json
from pathlib import Path

import cv2
import numpy as np
import yaml

from perception.cube50_pose import estimate_tabletop_cube50


class GlobalCandidates:
    def __init__(self, calibration_path, table_path, serial):
        calibration = yaml.safe_load(Path(calibration_path).read_text())
        if str(calibration['camera']['camera_serial']) != serial:
            raise ValueError('D415 calibration serial mismatch')
        self.transform = np.array(calibration['calibration']['T_base_camera']['matrix'])
        self.intrinsics = np.array(calibration['camera_intrinsics']['camera_matrix'])
        self.calibration_error = calibration['quality']['validation_error_m']
        frames = json.loads(Path(table_path).read_text())['frames']
        good = [f for f in frames if f['inlier_fraction'] >= .8 and f['rms_m'] <= .005]
        if len(good) < max(3, int(np.ceil(.6 * len(frames)))):
            raise ValueError('Table plane has insufficient qualified frames')
        self.normal = np.median([f['normal'] for f in good], axis=0)
        self.offset = float(np.median([f['offset_d'] for f in good]))

    def detect(self, image, depth_m, stamp_ns):
        hsv = cv2.cvtColor(image, cv2.COLOR_BGR2HSV)
        hue, saturation, value = cv2.split(hsv)
        mask = (((hue <= 15) | (hue >= 165)) & (saturation >= 85) & (value >= 45)).astype(np.uint8)
        contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        candidates = []
        for contour in sorted(contours, key=cv2.contourArea, reverse=True)[:8]:
            if cv2.contourArea(contour) < 500:
                break
            x, y, w, h = cv2.boundingRect(contour)
            # The depth fitter selects the points above the measured table.
            x0, y0 = max(0, x-w//10), max(0, y-h//10)
            x1, y1 = min(mask.shape[1], x+w+w//10), min(mask.shape[0], y+h+h//10)
            yy, xx = np.mgrid[y0:y1:2, x0:x1:2]
            z = depth_m[yy, xx]
            valid = np.isfinite(z) & (z > 0)
            rays = np.stack((xx[valid], yy[valid], np.ones(valid.sum())), axis=1)
            camera = np.linalg.solve(self.intrinsics, rays.T).T * z[valid, None]
            points = camera @ self.transform[:3, :3].T + self.transform[:3, 3]
            try:
                result = estimate_tabletop_cube50(points, self.normal, self.offset, min_points=40)
            except ValueError:
                continue
            candidates.append({
                'object_id': 'red_block',
                'status': 'provisional',
                'frame_id': 'openarm_body_link0',
                'bbox_xywh': [x, y, w, h],
                'center_base_xyz_m': result.center_base_xyz.tolist(),
                'quality': result.quality,
                'received_unix_ns': stamp_ns,
                'historical_calibration_validation_error_m': self.calibration_error,
                'base_frame_verified': False,
                'usable_for_motion': False,
            })
        return candidates
