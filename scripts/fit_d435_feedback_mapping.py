"""Fit a wrist mapping from paired D435 images and measured robot feedback."""
import argparse
import json
from pathlib import Path

import cv2
import numpy as np
import yaml

from run_d435_pose_alignment import detect_red_top_face_candidate, read_rows
from src.alignment.pixel_tcp_calibration import fit_pixel_tcp_mapping


def sample(pair):
    pixels = []
    for key in ('before_image', 'after_image'):
        image = cv2.imread(pair[key])
        if image is None:
            raise ValueError(f'Cannot read {pair[key]}')
        face = detect_red_top_face_candidate(image)
        if face.mask_touches_frame:
            raise ValueError(f'Clipped candidate in {pair[key]}')
        pixels.append(face.center_px)
    rows = read_rows(Path(pair['motion_csv']))
    t = np.array([float(row['elapsed_s']) for row in rows])
    xyz = np.array([[float(row[f'p{a}_actual']) for a in 'xyz'] for row in rows])
    start, end = t < 1.5, t >= t[-1] - 1.
    if start.sum() < 5 or end.sum() < 5 or t[-1] < 10:
        raise ValueError('Motion log lacks complete start and end hold windows')
    displacement = xyz[end].mean(axis=0) - xyz[start].mean(axis=0)
    if np.linalg.norm(displacement[:2]) < .001:
        raise ValueError('Measured XY motion is too small for this fit')
    return dict(lateral_motion_m=displacement[:2].tolist(),
                measured_z_m=float(displacement[2]),
                error_delta_px=(pixels[1]-pixels[0]).tolist(), source=pair)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--pairs', type=Path, required=True,
                        help='JSON with train and held_out arrays of before_image, after_image, motion_csv paths')
    parser.add_argument('--reference', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    pairs, reference = (json.loads(p.read_text()) for p in (args.pairs, args.reference))
    train, review = ([sample(pair) for pair in pairs[key]] for key in ('train', 'held_out'))
    if (len(train) < 2 or len(review) < 2
            or any(np.linalg.matrix_rank([s['lateral_motion_m'] for s in group], tol=.0005) != 2
                   for group in (train, review))):
        raise ValueError('Fit and held-out data each need independent measured X/Y motion')
    if ({s['source']['motion_csv'] for s in train} & {s['source']['motion_csv'] for s in review}):
        raise ValueError('Held-out samples must come from independent actions')
    mapping = fit_pixel_tcp_mapping(train, max_condition_number=20.)
    J = np.asarray(mapping.J_px_per_m)
    for row in review:
        observed = np.asarray(row['error_delta_px'])
        predicted = J @ row['lateral_motion_m']
        norm = np.linalg.norm(observed) * np.linalg.norm(predicted)
        row['predicted_delta_px'] = predicted.tolist()
        row['direction_cosine'] = float(predicted @ observed / norm) if norm else 0.
    passed = mapping.valid and all(row['direction_cosine'] >= .8 for row in review)
    result = dict(pixel_tcp_mapping=dict(
        valid=mapping.valid, arm_side='right', camera_serial=str(reference['camera_serial']),
        stream=reference['stream'], J_px_per_m=mapping.J_px_per_m,
        J_pinv_m_per_px=mapping.J_pinv_m_per_px, condition_number=mapping.condition_number,
        held_out_direction_check_passed=passed, calibration_samples=train, held_out=review),
        alignment=dict(gain=.5, pixel_error_threshold=4.))
    with args.output.open('x') as stream:
        yaml.safe_dump(result, stream)
    print(json.dumps(dict(passed=passed, condition_number=mapping.condition_number)))
    return 0 if passed else 1


if __name__ == '__main__':
    raise SystemExit(main())
