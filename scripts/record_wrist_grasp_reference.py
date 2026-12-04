#!/usr/bin/env python3
"""Stage-one teaching/reference recorder. Never opens CAN or sends robot commands."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))

import yaml
from alignment.grasp_reference import read_state, check_static, check_restored, modeled_tcp


def timestamp():
    return datetime.now(timezone.utc).isoformat()


def write_new(path, data):
    with path.open('x') as handle:
        json.dump(data, handle, indent=2)


def sample_states(cfg):
    states = []
    for _ in range(7):
        states.append(read_state(Path(cfg['state_file'])))
        time.sleep(0.05)
    check_static(states, cfg)
    return states


def load_points(session):
    return [json.loads(p.read_text()) for p in sorted(session.glob('point_*.json'))]


def record_point(args, cfg):
    points = load_points(args.session)
    kinds = [p['kind'] for p in points]
    if args.kind == 'observation' and points:
        raise ValueError('Use a new session to establish another observation reference')
    if args.kind != 'observation' and (not kinds or kinds[0] != 'observation'):
        raise ValueError('Record observation first')
    if 'grasp_success' in kinds:
        raise ValueError('Teaching is sealed after success; use a new session for a new attempt')
    if args.kind == 'grasp_success' and ('descent' not in kinds or not args.success_confirmed):
        raise ValueError('Need descent records and --success-confirmed after a real centered stable grasp')
    states = sample_states(cfg)
    path = args.session / f'point_{len(points):03d}_{args.kind}.json'
    write_new(path, {'kind': args.kind, 'recorded_at': timestamp(), 'state': states[-1],
        'modeled_tcp': modeled_tcp(states[-1], ROOT/cfg['robot_model']),
        'robot_model_sha256': hashlib.sha256((ROOT/cfg['robot_model']).read_bytes()).hexdigest(),
        'grasp_strategy':cfg['grasp_strategy'], 'orientation_policy':cfg['orientation_policy'],
        'state_window': states, 'note': args.note,
        'operator_confirmed_centered_stable_grasp': bool(args.success_confirmed),
        'command_semantics': 'measured absolute joint configuration; NOT a motion command',
        'automatic_replay_approved': False})
    print(f'Saved {path}')


def validate_capture_pose(points, states, cfg, args):
    current = states[-1]
    if args.block_repositioned and len(points) == 1 and points[0]['kind'] == 'observation':
        observation = points[0]['state']
        joint_error = max(abs(current['joints_rad'][k] - observation['joints_rad'][k])
                          for k in current['joints_rad'])
        gripper_error = abs(current['gripper_rad'] - observation['gripper_rad'])
        if math.degrees(joint_error) > cfg['max_restore_joint_difference_deg']:
            raise ValueError('Actual joints do not match the newly recorded observation pose')
        if math.degrees(gripper_error) > cfg['max_gripper_difference_deg']:
            raise ValueError('Actual gripper opening does not match the newly recorded observation pose')
        return {'max_joint_difference_deg': math.degrees(joint_error),
                'gripper_difference_deg': math.degrees(gripper_error),
                'physical_pose_accuracy_verified': False}
    return check_restored(points, current, cfg)


def capture_reference(args, cfg):
    if not (args.block_restored or args.block_repositioned) or not args.safe_pose_checked or not args.descent_verified:
        raise ValueError('Require --block-restored or --block-repositioned, --safe-pose-checked, and --descent-verified')
    if (args.session / 'reference.json').exists():
        raise ValueError('Reference already exists; use a new session')
    points = load_points(args.session)
    # Validate the teaching sequence and current restore before opening the camera.
    validate_capture_pose(points, sample_states(cfg), cfg, args)
    import cv2
    import numpy as np
    import pyrealsense2 as rs

    pipeline = rs.pipeline()
    config = rs.config()
    config.enable_device(cfg['camera_serial'])
    config.enable_stream(rs.stream.color, cfg['width'], cfg['height'], rs.format.bgr8, cfg['fps'])
    if not args.rgb_only:
        config.enable_stream(rs.stream.depth, cfg['width'], cfg['height'], rs.format.z16, cfg['fps'])
    profile = pipeline.start(config)
    align = rs.align(rs.stream.color) if not args.rgb_only else None
    window = 'Grasp reference: C freeze | four top corners in order | S save | R reset | Q quit'
    clicked, frozen = [], None

    def mouse(event, x, y, flags, param):
        if event == cv2.EVENT_LBUTTONDOWN and frozen is not None and len(clicked) < 4:
            clicked.append([x, y])

    try:
        cv2.namedWindow(window, cv2.WINDOW_NORMAL)
        cv2.setMouseCallback(window, mouse)
        for _ in range(15):
            pipeline.wait_for_frames(3000)
        while True:
            frames = pipeline.wait_for_frames(3000)
            live = np.asanyarray(frames.get_color_frame().get_data()).copy()
            image = (frozen['rgb'] if frozen is not None else live).copy()
            for point in clicked:
                cv2.circle(image, tuple(point), 4, (0, 255, 0), -1)
            if len(clicked) > 1:
                cv2.polylines(image, [np.array(clicked)], len(clicked) == 4, (0, 255, 0), 1)
            cv2.imshow(window, image)
            key = cv2.waitKey(20) & 0xff
            if key in (ord('q'), 27) or cv2.getWindowProperty(window, cv2.WND_PROP_VISIBLE) < 1:
                return
            if key == ord('r'):
                frozen, clicked = None, []
            if key == ord('c'):
                try:
                    before = sample_states(cfg)
                    for _ in range(3):
                        frames = pipeline.wait_for_frames(3000)
                    receipt = time.time()
                    if align is not None:
                        frames = align.process(frames)
                    color = frames.get_color_frame()
                    depth = frames.get_depth_frame() if not args.rgb_only else None
                    if not color:
                        raise ValueError('No wrist RGB frame received')
                    if not args.rgb_only and not depth:
                        raise ValueError('No wrist depth frame received')
                    after = sample_states(cfg)
                    states = before + after
                    guard = check_static(states, cfg)
                    chosen = min(states, key=lambda s: abs(s['_snapshot']['file_mtime_s'] - receipt))
                    restore = validate_capture_pose(points, states, cfg, args)
                    intr = color.profile.as_video_stream_profile().intrinsics
                    frozen = {'rgb': np.asanyarray(color.get_data()).copy(),
                        'depth': np.asanyarray(depth.get_data()).copy() if depth else None, 'state': chosen,
                        'modeled_tcp': modeled_tcp(chosen, ROOT/cfg['robot_model']),
                        'state_window': states, 'guard': guard, 'restore': restore,
                        'host_receipt_s': receipt, 'camera_timestamp_ms': color.get_timestamp(),
                        'camera_timestamp_domain': str(color.get_frame_timestamp_domain()),
                        'frame_number': color.get_frame_number(),
                        'depth_scale_m_per_unit': profile.get_device().first_depth_sensor().get_depth_scale() if depth else None,
                        'intrinsics': {'fx': intr.fx, 'fy': intr.fy, 'ppx': intr.ppx,
                            'ppy': intr.ppy, 'coeffs': list(intr.coeffs), 'model': str(intr.model)}}
                    clicked = []
                    print('Frozen. Click the four TOP face corners in perimeter order, then S.')
                except ValueError as exc:
                    print(f'Capture rejected: {exc}')
                    frozen, clicked = None, []
            if key == ord('s') and frozen is not None:
                try:
                    if len(clicked) != 4:
                        raise ValueError('Select four visible top-face corners')
                    quad = np.array(clicked, dtype=np.float32)
                    if not cv2.isContourConvex(quad) or abs(cv2.contourArea(quad)) < 100:
                        raise ValueError('Need a nondegenerate convex top-face polygon')
                    # Perspective image of a square: its center is the diagonal intersection.
                    homography = cv2.getPerspectiveTransform(np.array([[0,0],[1,0],[1,1],[0,1]], np.float32), quad)
                    center = cv2.perspectiveTransform(np.array([[[.5,.5]]], np.float32), homography)[0,0]
                    validate_capture_pose(points, sample_states(cfg), cfg, args)
                    rgb_path, depth_path = args.session/'reference_rgb.png', args.session/'reference_depth.npy'
                    if rgb_path.exists() or (not args.rgb_only and depth_path.exists()):
                        raise ValueError('Reference assets already exist; do not overwrite')
                    rgb = frozen.pop('rgb'); depth = frozen.pop('depth')
                    if not cv2.imwrite(str(rgb_path), rgb):
                        raise RuntimeError('RGB write failed')
                    if depth is not None:
                        with depth_path.open('xb') as handle:
                            np.save(handle, depth)
                    frozen.update({'stage': 'reference_establishment', 'created_at': timestamp(),
                        'camera_serial': cfg['camera_serial'], 'stream': {k:cfg[k] for k in ('width','height','fps')},
                        'top_face_polygon_px': clicked, 'top_face_center_px': center.tolist(),
                        'top_face_edge_angle_deg': float(np.degrees(np.arctan2(*(quad[1]-quad[0])[::-1]))),
                        'top_face_source': 'operator labelled, not automatic detection',
                        'operator_attestations': {'block_restored_to_successful_grasp_location': args.block_restored,
                            'block_repositioned_for_alignment': args.block_repositioned,
                            'safe_observation_physically_checked': True, 'manual_descent_verified': True,
                            'note': args.note},
                        'teaching_points_sha256': {p.name:hashlib.sha256(p.read_bytes()).hexdigest()
                            for p in sorted(args.session.glob('point_*.json'))},
                        'config': cfg, 'rgb_path': rgb_path.name,
                        'depth_path': depth_path.name if depth is not None else None,
                        'depth_available': depth is not None,
                        'depth_capture_note': None if depth is not None else 'RGB-only capture explicitly selected because D435 depth stream returned no frames.',
                        'rgb_sha256': hashlib.sha256(rgb_path.read_bytes()).hexdigest(),
                        'exact_hardware_synchronization_verified': False,
                        'automatic_detection_validated': False, 'automatic_motion_authorized': False,
                        'physical_alignment_accuracy_independently_verified': False})
                    write_new(args.session/'reference.json', frozen)
                    print(f'Saved reference in {args.session}; stage 1 only, no motion authorized')
                    return
                except ValueError as exc:
                    print(f'Save rejected: {exc}')
    finally:
        pipeline.stop()
        cv2.destroyAllWindows()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', type=Path, default=ROOT/'config/local_cube_grasp_mvp.yaml')
    parser.add_argument('--session', type=Path, required=True)
    parser.add_argument('--note', required=True, help='Physical setup and verification evidence')
    sub = parser.add_subparsers(dest='command', required=True)
    teach = sub.add_parser('teach-point')
    teach.add_argument('--kind', choices=['observation','descent','grasp_success'], required=True)
    teach.add_argument('--success-confirmed', action='store_true')
    capture = sub.add_parser('capture-reference')
    capture.add_argument('--rgb-only', action='store_true',
                         help='Capture RGB and intrinsics only; records depth as unavailable.')
    for name in ['block-restored','block-repositioned','safe-pose-checked','descent-verified']:
        capture.add_argument('--'+name, action='store_true')
    args = parser.parse_args()
    cfg = yaml.safe_load(args.config.read_text())
    args.session.mkdir(parents=True, exist_ok=True)
    if args.command == 'teach-point':
        record_point(args, cfg)
    else:
        capture_reference(args, cfg)


if __name__ == '__main__':
    main()
