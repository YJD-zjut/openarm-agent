"""Observe a taught wrist target and optionally execute bounded XY pose corrections."""
import argparse
import json
import time
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import cv2
import numpy as np
from scipy.spatial.transform import Rotation
import yaml

from run_right_vla_step import ROOT, SerialChainKinematics, move_to_pose, read_rows, vector
from src.alignment.local_visual_servo import LocalVisualServo, VisualServoState
from src.alignment.pixel_tcp_calibration import PixelTcpMapping
from src.perception.wrist_top_face import detect_red_top_face_candidate
from src.skills.move_to_pose import execute_pose_goal


def align(observe, servo, target, pose, execute, output, previous, binary, max_steps):
    initial = None
    state = VisualServoState(np.zeros(2))
    previous_error = None
    result = {}
    try:
        initial = pose(previous) if execute else None
        for i in range(max_steps + 1):
            folder = output / f'observation_{i:02d}'
            folder.mkdir()
            image, stamp = observe()
            if not cv2.imwrite(str(folder / 'image.png'), image):
                raise OSError('Failed to save observation')
            item = {'frame': stamp}
            result = item
            try:
                face = detect_red_top_face_candidate(image)
                if face.mask_touches_frame:
                    raise ValueError('Detected face touches image boundary')
                error = face.center_px - target
                magnitude = float(np.linalg.norm(error))
                item.update(error_px=error.tolist(), error_norm_px=magnitude)
                if not execute:
                    item['status'] = 'observed'
                    break
                current = pose(previous)
                state.accumulated_lateral_m = current[:2, 3] - initial[:2, 3]
                delta, status = servo.compute_step(error, state)
                if status == 'aligned':
                    item['status'] = 'aligned'
                    break
                if previous_error is not None and magnitude >= previous_error:
                    item['status'] = 'visual_error_not_decreasing'
                    break
                if i == max_steps or np.linalg.norm(delta) < 1e-6:
                    item['status'] = 'correction_limit'
                    break
                if np.linalg.norm(state.accumulated_lateral_m) >= servo.max_total_offset_m:
                    item['status'] = 'correction_limit'
                    break
                goal = dict(position_m=(current[:3, 3] + np.r_[delta, 0.]).tolist(),
                            orientation_xyzw=Rotation.from_matrix(initial[:3, :3]).as_quat().tolist(),
                            frame='openarm_body_link0')
                action = folder / 'action'
                feedback = execute_pose_goal(goal, execute, previous=previous, output=action, binary=binary)
                item.update(status=feedback['status'], goal=goal, motion=feedback,
                            starting_fk_m=current[:3, 3].tolist())
                if (action / 'motion.csv').exists():
                    item['terminal_fk_m'] = pose(action)[:3, 3].tolist()
                if feedback['status'] != 'reached':
                    break
                previous, previous_error = action, magnitude
            finally:
                (folder / 'observation.json').write_text(json.dumps(item, indent=2) + '\n')
    except (OSError, RuntimeError, ValueError) as error:
        result = {'status': 'failed', 'error': str(error)}
    (output / 'summary.json').write_text(json.dumps(result, indent=2) + '\n')
    return result


def main():
    import pyrealsense2 as rs

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--reference', type=Path, required=True)
    parser.add_argument('--mapping', type=Path, default=ROOT / 'config/local_alignment.yaml')
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--previous', type=Path)
    parser.add_argument('--execute', action='store_true')
    parser.add_argument('--max-step-mm', type=float, default=.8)
    parser.add_argument('--max-total-mm', type=float, default=4.)
    parser.add_argument('--max-steps', type=int, default=3)
    args = parser.parse_args()
    if not (0 < args.max_step_mm <= 5. and 0 < args.max_total_mm <= 5.
            and 1 <= args.max_steps <= 5):
        parser.error('Invalid local correction limits')
    taught = json.loads(args.reference.read_text())
    stream = taught['stream']
    serial = str(taught['camera_serial'])
    config = yaml.safe_load(args.mapping.read_text())
    mapping = config['pixel_tcp_mapping']
    servo = None
    if args.execute:
        if not args.previous:
            parser.error('--execute requires the last verified hold/action log')
        if not mapping.get('valid') or str(mapping.get('camera_serial')) != serial:
            parser.error('Execution requires a valid pixel-to-TCP mapping for the taught camera serial')
        if not mapping.get('held_out_direction_check_passed') or mapping.get('stream') != stream:
            parser.error('Execution requires a feedback-validated mapping for the taught stream')
        if mapping.get('arm_side') != 'right':
            parser.error('Execution requires a right-arm mapping')
        servo = LocalVisualServo(PixelTcpMapping(
            valid=True, J_px_per_m=mapping['J_px_per_m'],
            J_pinv_m_per_px=mapping['J_pinv_m_per_px'],
            condition_number=float(mapping['condition_number'])), config['alignment'])
        servo.max_step_m = args.max_step_mm / 1000.
        servo.max_total_offset_m = args.max_total_mm / 1000.
    model = None
    if args.execute:
        model = SerialChainKinematics.from_urdf_file(
            ROOT / 'generated/v10_bimanual_stock_gravity.urdf', 'right')

    def pose(folder):
        return model.forward(vector(read_rows(folder / 'motion.csv')[-1], 'q_actual'))

    pipeline, cfg = rs.pipeline(), rs.config()
    cfg.enable_device(serial)
    cfg.enable_stream(rs.stream.color, stream['width'], stream['height'], rs.format.bgr8, stream['fps'])
    args.output.mkdir()
    pipeline.start(cfg)

    def observe():
        pipeline.wait_for_frames(2000)
        frame = pipeline.wait_for_frames(2000).get_color_frame()
        if not frame:
            raise RuntimeError('No wrist color frame')
        return np.asanyarray(frame.get_data()).copy(), {
            'camera_ms': frame.get_timestamp(), 'host_monotonic_ns': time.monotonic_ns(),
            'frame_number': frame.get_frame_number(), 'serial': serial}

    try:
        for _ in range(10):
            pipeline.wait_for_frames(2000)
        result = align(observe, servo, np.asarray(taught['top_face_center_px']), pose,
                       move_to_pose if args.execute else None, args.output, args.previous,
                       ROOT / 'generated/pose6d_runtime/build/cartesian_outer_loop', 3)
        print(json.dumps(result, indent=2))
        return 0 if result['status'] in ('observed', 'aligned') else 1
    finally:
        pipeline.stop()


if __name__ == '__main__':
    raise SystemExit(main())
