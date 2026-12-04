#!/usr/bin/env python3
"""Export recorded wrist observations for offline VLM evaluation only."""
import argparse
import json
from pathlib import Path
import shutil
import sys

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from wrist_grounding import project, estimate_target_plane_range, in_view

ARCHIVES = {
    'red_far': 'right_easg_red_block_20261126/block_125mm',
    'red_near': 'right_easg_after_can_repair_20261126/red_block_recheck',
    'red_offset': 'right_easg_extrinsic_validation_20261125/controlled_A2_red_block',
    'no_target_board': 'right_easg_extrinsic_validation_20261125/controlled_A2_board_ray',
}


def read(path):
    return json.loads(path.read_text())


def write(path, value):
    path.write_text(json.dumps(value, indent=2, allow_nan=False) + '\n')


def draw(image, uv):
    canvas = image.copy()
    pixels = np.rint(uv).astype(int)
    for label, color, end in zip('XYZ', ((0, 0, 255), (0, 210, 0), (255, 120, 0)), pixels[1:]):
        cv2.arrowedLine(canvas, tuple(pixels[0]), tuple(end), color, 2, cv2.LINE_AA, tipLength=.22)
        cv2.putText(canvas, '+' + label, tuple(end), cv2.FONT_HERSHEY_SIMPLEX, .48, color, 2)
    cv2.putText(canvas, 'UNVERIFIED | candidate TCP axes', (8, 24),
                cv2.FONT_HERSHEY_SIMPLEX, .56, (255, 255, 255), 2, cv2.LINE_AA)
    return canvas


def export_sample(dst, name, image, meta, candidate, source, *, depth=None, roi=None,
                  observation=None, source_jpeg=None, note=None, archived_range=None):
    sample = dst / name
    sample.mkdir()
    if source_jpeg:
        shutil.copyfile(source_jpeg, sample / 'A.jpg')
    else:
        cv2.imwrite(str(sample / 'A.png'), image)
    T = np.linalg.inv(candidate)
    origin, axis = T[:3, 3], T[:3, 2]
    projection = project(np.vstack([origin, origin + .010 * T[:3, :3].T]), meta['intrinsics'])
    assert in_view(projection, image.shape[1], image.shape[0], margin=2)
    assert np.all(np.linalg.norm(projection[1:] - projection[0], axis=1) >= 2)
    overlay = draw(image, projection)
    cv2.imwrite(str(sample / 'B_unverified.png'), overlay)
    pair = observation or {}
    grounding = pair.get('grounding', {})
    record = dict(source=source, note=note, camera_serial='216322071123', rgbd=meta,
                  revision=pair.get('revision'), joint_state=pair.get('joint_state'),
                  T_base_tcp=grounding.get('T_base_tcp'),
                  frames=dict(base='openarm_body_link0', tcp='openarm_right_hand_tcp',
                              camera='d435_color_optical_frame', transform='T_parent_child maps child coordinates to parent',
                              translation='m', rotation='rotation vector in rad', image='+u right, +v down'),
                  candidate_T_tcp_camera=candidate.tolist(), axis_length_m=.010,
                  axis_pixels=dict(zip(('origin','+X','+Y','+Z'),projection.tolist())),
                  extrinsic_review_status='extrinsic_review_missing', projection_verified=False,
                  approach_path_observed=False, usable_for_action=False)
    if record['T_base_tcp'] is None:
        record['tcp_pair_status'] = 'missing_for_this_rgb_frame'
    else:
        record['tcp_pair_status'] = 'archived_same_revision_fk'
        record['joint_rgb_skew_ms'] = grounding.get('joint_rgb_skew_ms')
    depth_result = None
    evidence = dict(manual_target_patch_polygon_px=roi, verified_tcp_action_label=None)
    if roi is not None:
        moments=cv2.moments(np.asarray(roi, np.int32))
        evidence['patch_center_px']=[moments['m10']/moments['m00'], moments['m01']/moments['m00']]
    if depth is not None:
        np.save(sample / 'aligned_depth_m.npy', depth, allow_pickle=False)
        valid = np.isfinite(depth) & (depth > 0)
        record['aligned_depth_valid_fraction'] = float(valid.mean())
        if roi:
            mask = np.zeros(depth.shape, np.uint8)
            cv2.fillConvexPoly(mask, np.asarray(roi, np.int32), 1)
            record['roi_valid_depth_fraction'] = float(valid[mask == 1].mean())
            if (meta['depth_timestamp_domain'] != meta['color_timestamp_domain']
                    or abs(meta['depth_timestamp_ms']-meta['color_timestamp_ms']) > 20):
                record['range_rejection'] = 'rgb_depth_timestamp_mismatch'
            else:
                try:
                    depth_result = estimate_target_plane_range(origin, axis, meta['intrinsics'],
                                                               depth, meta['depth_from_color'], mask)
                except ValueError as error:
                    record['range_rejection'] = str(error)
    else:
        record['range_rejection'] = 'aligned_depth_array_not_preserved'
        if (archived_range and archived_range['revision'] == record['revision']
                and archived_range['received_unix_ns'] == meta['received_unix_ns']
                and archived_range['target_plane_distance_m'] > 0
                and archived_range['usable_for_action'] is False):
            depth_result = archived_range
            record['range_source'] = 'archived_same_revision_diagnostic'
            record['depth_replay_limitation'] = record.pop('range_rejection')
    record['diagnostic_distance_valid'] = depth_result is not None
    record['diagnostic_range'] = depth_result
    if depth_result:
        canvas = overlay.copy()
        cv2.putText(canvas, f"Candidate +Z to selected plane: {depth_result['target_plane_distance_m']*1000:.1f} mm",
                    (8, 460), cv2.FONT_HERSHEY_SIMPLEX, .51, (255,255,255), 2, cv2.LINE_AA)
        cv2.imwrite(str(sample / 'C_unverified.png'), canvas)
    write(sample / 'metadata.json', record)
    write(sample / 'evaluation_only.json', evidence)
    return dict(id=name, A=True, B_diagnostic=True, C_diagnostic=depth_result is not None,
                same_revision_tcp=record['T_base_tcp'] is not None, aligned_depth=depth is not None,
                motion_ground_truth=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    parser.add_argument('--live', action='store_true', help='Capture a static frame via the existing read-only camera code')
    args = parser.parse_args()
    dst = args.output
    dst.mkdir(exist_ok=False)
    logs = ROOT / 'logs'
    candidate_path = logs / 'right_easg_extrinsic_validation_20261125/refit_heldout_report.json'
    candidate = np.asarray(read(candidate_path)['T_tcp_camera'])
    samples = []
    for name, folder in ARCHIVES.items():
        src = logs / folder
        metas = read(src / 'metadata.json')
        archive = src / 'aligned_frames.npz'
        result = read(src / 'result.json')
        roi = result.get('fixed_manual_roi_polygon_px') or result.get('top_face_polygon_px')
        with np.load(archive, allow_pickle=False) as data:
            colors, depths = data['rgb'], data['depth_m']
        # A session is one scene. Choose the first frame with a successful diagnostic,
        # or retain frame zero and its rejection. Repeated frames do not inflate N.
        index = 0
        if roi:
            mask = np.zeros(depths.shape[1:], np.uint8)
            cv2.fillConvexPoly(mask, np.asarray(roi, np.int32), 1)
            inv = np.linalg.inv(candidate)
            for i, (depth, meta) in enumerate(zip(depths, metas)):
                try:
                    estimate_target_plane_range(inv[:3, 3], inv[:3, 2], meta['intrinsics'],
                                                depth, meta['depth_from_color'], mask)
                except ValueError:
                    continue
                index = i
                break
        samples.append(export_sample(dst, name, colors[index], metas[index], candidate,
                       dict(archive=str(archive.relative_to(ROOT)), index=index),
                       depth=depths[index], roi=roi,
                       note='Same RGB and depth frame. Other session snapshots are not substituted for joint feedback.'))
    prefix = logs / 'right_easg_tcp_plusz_20261126'
    paired = {
        'partially_occluded': (next(prefix.glob('post_closed_observation_*/0.jpg')),
                               next(prefix.glob('post_closed_observation_*/0.json')), [[442,55],[568,38],[621,143],[515,162]]),
        'near_center': (next(prefix.glob('gripper_full_open_*/approach_review_*/trial/second_approach_offline/rebound_execution/after.jpg')),
                        next(prefix.glob('gripper_full_open_*/approach_review_*/trial/second_approach_offline/rebound_execution/after.json')),
                        [[430,125],[545,101],[607,205],[490,249]]),
    }
    for name, (image, state, roi) in paired.items():
        obs = read(state)
        obs = obs.get('observation', obs)
        samples.append(export_sample(dst, name, cv2.imread(str(image)),
                       obs['grounding']['rgbd'], candidate,
                       dict(rgb=str(image.relative_to(ROOT)), observation=str(state.relative_to(ROOT))),
                       observation=obs, source_jpeg=image, roi=roi,
                       note='RGB and FK share a revision. No aligned depth array in this observation record.'))
    # The pre-approach recording stored the image, FK transform and range
    # together, but did not persist the joint message or aligned depth array.
    gripper = prefix / 'gripper_full_open_193820'
    item = read(gripper / 'open_observation.json')[0]
    image = gripper / 'open_0.jpg'
    measurement = item['measurement']
    meta = dict(read(paired['near_center'][1])['grounding']['rgbd'])
    # Static stream intrinsics from the same serial, no borrowed frame timestamps.
    meta = dict(intrinsics=meta['intrinsics'], received_unix_ns=measurement['received_unix_ns'],
                color_timestamp_ms=None, depth_timestamp_ms=None,
                color_timestamp_domain=None, depth_timestamp_domain=None)
    samples.append(export_sample(dst, 'open_gripper', cv2.imread(str(image)), meta, candidate,
                   dict(rgb=str(image.relative_to(ROOT)),
                        observation=str((gripper / 'open_observation.json').relative_to(ROOT))),
                   observation=dict(revision=item['revision'], grounding=dict(T_base_tcp=item['tcp'])),
                   source_jpeg=image, roi=measurement['target_polygon_px'], archived_range=measurement,
                   note='Same-revision FK and archived range result. Intrinsics from the same recorded stream; raw depth and source timestamps absent.'))
    live = {'attempted': args.live}
    if args.live:
        import time
        from run_readonly_robot_bridge import CachedCamera
        camera = CachedCamera('216322071123', grounded=True)
        try:
            deadline = time.monotonic()+7
            while time.monotonic()<deadline:
                try:
                    _, _, _, _, pixels, depth, meta = camera.fresh_frame()
                    if depth is not None:
                        break
                except RuntimeError:
                    pass
                time.sleep(.1)
            else:
                raise RuntimeError('No aligned live frame within 7 seconds')
            samples.append(export_sample(dst, 'live_static', pixels, meta, candidate,
                           dict(source='CachedCamera real D435'), depth=depth,
                           note='No historical joint state substituted. No target label assigned.'))
            live.update(success=True, rgbd=meta, joint_state_available=False)
        except RuntimeError as error:
            live.update(success=False, reason=str(error))
        finally:
            camera.close()
    write(dst / 'manifest.json', dict(samples=samples, live=live, hardware_commands_sent=0,
                                    candidate_source=str(candidate_path.relative_to(ROOT)),
                                    dataset_type='offline_unverified_diagnostic'))


if __name__ == '__main__':
    main()
