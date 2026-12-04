"""Read-only TCP action-frame grounding for aligned wrist RGB-D."""
import hashlib
import json
from pathlib import Path

import cv2
import numpy as np


def project(points, intrinsics):
    points = np.asarray(points, dtype=float)
    if np.any(points[:, 2] <= 0) or not np.isfinite(points).all():
        raise ValueError('point_behind_camera')
    model = intrinsics['model']
    coeffs = np.asarray(intrinsics['coeffs'], dtype=float)
    if model == 'distortion.inverse_brown_conrady' and np.all(coeffs == 0):
        model = 'distortion.none'
    if model not in ('distortion.none', 'distortion.brown_conrady'):
        raise ValueError('unsupported_color_distortion')
    k = np.array([[intrinsics['fx'], 0, intrinsics['ppx']],
                  [0, intrinsics['fy'], intrinsics['ppy']], [0, 0, 1.]])
    distortion = intrinsics['coeffs'] if model.endswith('.brown_conrady') else np.zeros(5)
    uv, _ = cv2.projectPoints(points, np.zeros(3), np.zeros(3), k, np.asarray(distortion))
    return uv.reshape(-1, 2)


def in_view(uv, width, height, margin=0):
    return np.all((uv >= margin) & (uv <= np.array([width - 1, height - 1]) - margin))


def color_depth_patch(depth, u, v, intr, depth_from_color):
    patch = depth[v-1:v+2, u-1:u+2]
    xy = np.array([(x, y) for y in range(v-1, v+2) for x in range(u-1, u+2)], dtype=float)
    k = np.array([[intr['fx'], 0, intr['ppx']], [0, intr['fy'], intr['ppy']], [0, 0, 1.]])
    distortion = intr['coeffs'] if intr['model'] == 'distortion.brown_conrady' else np.zeros(5)
    normalized = cv2.undistortPoints(xy, k, np.asarray(distortion)).reshape(-1, 2)
    rays = np.column_stack([normalized, np.ones(9)])
    denominator = rays @ np.asarray(depth_from_color['z_row'])
    if np.any(denominator <= 0) or not np.isfinite(denominator).all():
        raise ValueError('invalid_depth_to_color_geometry')
    raw_z = patch.ravel()
    valid = np.isfinite(raw_z) & (raw_z > 0)
    return (raw_z[valid] - depth_from_color['z_translation_m']) / denominator[valid]


def approach_distance(origin, axis, intrinsics, depth, depth_from_color):
    """Find the first observed front-to-back surface crossing on TCP +Z."""
    distances = np.linspace(0, .4, 201)
    points = origin + distances[:, None] * axis
    uv = project(points, intrinsics)
    previous = None
    for distance, point, pixel in zip(distances, points, uv):
        if not in_view(pixel, depth.shape[1], depth.shape[0], margin=2):
            raise ValueError('approach_ray_out_of_view')
        u, v = np.rint(pixel).astype(int)
        valid = color_depth_patch(depth, u, v, intrinsics, depth_from_color)
        valid = valid[np.isfinite(valid) & (valid > 0)]
        if len(valid) < 7 or np.ptp(valid) > .010:
            raise ValueError('approach_depth_hole_or_discontinuity')
        measured_z = float(np.median(valid))
        gap = measured_z - point[2]
        if previous is None and gap <= .003:
            raise ValueError('approach_origin_occluded_or_on_surface')
        if gap <= 0:
            last_distance, last_gap, last_z = previous
            if abs(measured_z - last_z) > .010:
                raise ValueError('approach_depth_discontinuity')
            return float(last_distance + (distance - last_distance) * last_gap / (last_gap - gap))
        previous = distance, gap, measured_z
    raise ValueError('no_visible_surface_within_0p4m')


class WristGrounding:
    def __init__(self, serial, model_path, review_path=None, mount_id=None):
        self.serial = serial
        self.model_sha256 = hashlib.sha256(Path(model_path).read_bytes()).hexdigest()
        from controllers.serial_chain_kinematics import SerialChainKinematics
        self.fk = SerialChainKinematics.from_urdf_file(model_path, 'right')
        self.t_tcp_camera = None
        self.review_status = 'extrinsic_review_missing'
        if review_path:
            try:
                review = json.loads(Path(review_path).read_text())
                if not (review['review_status'] == 'verified_current_mount'
                        and mount_id and review['mount_id'] == mount_id
                        and review['camera_serial'] == serial
                        and review['camera_frame'] == 'd435_color_optical_frame'
                        and review['tcp_frame'] == self.fk.tip_link
                        and review['urdf_sha256'] == self.model_sha256
                        and str(review['validation_evidence']).strip()
                        and review['validation_evidence']
                        and review['approach_axis_tcp'] == '+z'):
                    raise ValueError('review identity or evidence missing')
                evidence_path = Path(review_path).parent / review['validation_evidence']
                if hashlib.sha256(evidence_path.read_bytes()).hexdigest() != review['validation_sha256']:
                    raise ValueError('validation evidence digest mismatch')
                matrix = np.asarray(review['T_tcp_camera'], dtype=float)
                if (matrix.shape != (4, 4) or not np.isfinite(matrix).all()
                        or not np.allclose(matrix[3], [0, 0, 0, 1])
                        or not np.allclose(matrix[:3, :3].T @ matrix[:3, :3], np.eye(3), atol=1e-5)
                        or not np.isclose(np.linalg.det(matrix[:3, :3]), 1, atol=1e-5)):
                    raise ValueError('invalid rigid transform')
                self.t_tcp_camera = matrix
                self.review_status = 'verified_current_mount'
            except (OSError, KeyError, TypeError, ValueError):
                self.review_status = 'extrinsic_review_invalid_or_mismatched'

    def evaluate(self, pixels, depth, meta, joints, now_ns):
        overlay = pixels.copy()
        intr = meta['intrinsics']
        color_ms = meta['color_timestamp_ms']
        rgb_host_clock = (meta['color_timestamp_domain'] in
                          ('timestamp_domain.global_time', 'timestamp_domain.system_time')
                          and np.isfinite(color_ms))
        rgb_ns = int(color_ms * 1e6) if rgb_host_clock else None
        reasons = []
        result = {
            'usable_for_action': False, 'reasons': reasons, 'projection_valid': False,
            'distance_valid': False, 'approach_distance_m': None,
            'approach_surface_px': None, 'projection_px': None, 'axis_length_m': .030,
            'aligned_depth_valid_fraction': None,
            'camera_serial': self.serial, 'camera_frame': 'd435_color_optical_frame',
            'tcp_frame': self.fk.tip_link, 'base_frame': self.fk.base_link,
            'urdf_sha256': self.model_sha256, 'approach_axis_tcp': [0, 0, 1],
            'action_units': {'translation': 'm', 'rotation_vector': 'rad'},
            'extrinsic_review_status': self.review_status,
            'T_base_tcp': None, 'T_tcp_camera': None, 'T_camera_tcp': None,
            'joint_rgb_skew_ms': None, 'rgbd': meta,
        }
        if self.t_tcp_camera is None:
            reasons.append(self.review_status)
        else:
            result['T_tcp_camera'] = self.t_tcp_camera.tolist()
        if (rgb_ns is None or rgb_ns <= 0
                or not -10_000_000 <= meta['received_unix_ns'] - rgb_ns <= 100_000_000):
            reasons.append('rgb_capture_clock_unverified')
            rgb_ns = None
        if joints is None:
            reasons.append('joint_state_missing_or_stale')
        else:
            stamp = joints['stamp_ns']
            skew = abs(rgb_ns - stamp) if rgb_ns is not None else None
            result['joint_rgb_skew_ms'] = skew / 1e6 if skew is not None else None
            if not (0 < stamp <= now_ns and now_ns - stamp <= 250_000_000
                    and skew is not None and skew <= 50_000_000
                    and abs(joints['received_unix_ns'] - stamp) <= 100_000_000):
                reasons.append('joint_rgb_timestamp_mismatch')
            else:
                result['T_base_tcp'] = self.fk.forward(np.asarray(joints['position'])).tolist()

        if (intr['height'], intr['width']) != pixels.shape[:2]:
            reasons.append('intrinsics_image_size_mismatch')
        elif self.t_tcp_camera is not None and result['T_base_tcp'] is not None:
            transform = np.linalg.inv(self.t_tcp_camera)
            result['T_camera_tcp'] = transform.tolist()
            origin, rotation = transform[:3, 3], transform[:3, :3]
            try:
                uv = project(np.vstack([origin, origin + .030 * rotation.T]), intr)
                if not in_view(uv, pixels.shape[1], pixels.shape[0], margin=2):
                    raise ValueError('tcp_or_axis_out_of_view')
                if np.any(np.linalg.norm(uv[1:] - uv[0], axis=1) < 2):
                    raise ValueError('tcp_axis_projection_degenerate')
                result['projection_valid'] = True
                result['projection_px'] = dict(zip(('origin', 'x', 'y', 'z'), uv.tolist()))
                start, *ends = np.rint(uv).astype(int)
                for label, color, end in zip('XYZ', ((0, 0, 255), (0, 220, 0), (255, 100, 0)), ends):
                    cv2.arrowedLine(overlay, start, end, color, 2, cv2.LINE_AA, tipLength=.25)
                    cv2.putText(overlay, label, end, cv2.FONT_HERSHEY_SIMPLEX, .45, color, 1)
            except ValueError as error:
                reasons.append(str(error))

        depth_ok = depth is not None and depth.shape == pixels.shape[:2]
        if depth_ok:
            result['aligned_depth_valid_fraction'] = float(np.mean(np.isfinite(depth) & (depth > 0)))
        if not depth_ok:
            reasons.append('aligned_depth_unavailable')
        elif (meta['depth_timestamp_domain'] != meta['color_timestamp_domain']
              or not np.isfinite([meta['depth_timestamp_ms'], meta['color_timestamp_ms']]).all()
              or abs(meta['depth_timestamp_ms'] - meta['color_timestamp_ms']) > 20.):
            reasons.append('rgb_depth_timestamp_mismatch')
        elif not meta.get('depth_from_color'):
            reasons.append('depth_to_color_geometry_unavailable')
        elif result['projection_valid']:
            try:
                distance = approach_distance(origin, rotation[:, 2], intr, depth, meta['depth_from_color'])
                result['distance_valid'] = True
                result['approach_distance_m'] = distance
                hit = project([origin + distance * rotation[:, 2]], intr)[0]
                result['approach_surface_px'] = hit.tolist()
                cv2.circle(overlay, np.rint(hit).astype(int), 4, (255, 100, 0), 2, cv2.LINE_AA)
            except ValueError as error:
                reasons.append(str(error))
        result['usable_for_action'] = result['projection_valid'] and result['distance_valid'] and not reasons
        banner = (f'TCP +Z surface: {result["approach_distance_m"] * 1000:.1f} mm'
                  if result['usable_for_action'] else 'GROUNDING UNAVAILABLE')
        cv2.rectangle(overlay, (0, 0), (pixels.shape[1], 27), (0, 0, 0), -1)
        cv2.putText(overlay, banner, (8, 19), cv2.FONT_HERSHEY_SIMPLEX, .54, (255, 255, 255), 1)
        return overlay, result


def estimate_target_plane_range(origin, axis, intrinsics, depth, depth_from_color, target_mask):
    """Estimate range to an explicitly selected visible plane, without clearing the ray."""
    depth = np.asarray(depth)
    mask = np.asarray(target_mask, dtype=bool)
    if mask.shape != depth.shape or depth.ndim != 2:
        raise ValueError('target_mask_shape_mismatch')
    ys, xs = np.nonzero(mask & np.isfinite(depth) & (depth > 0))
    if len(xs) < 50:
        raise ValueError('insufficient_target_depth')
    k = np.array([[intrinsics['fx'], 0, intrinsics['ppx']],
                  [0, intrinsics['fy'], intrinsics['ppy']], [0, 0, 1.]])
    model = intrinsics['model']
    coeffs = np.asarray(intrinsics['coeffs'], dtype=float)
    if model == 'distortion.inverse_brown_conrady' and np.all(coeffs == 0):
        model = 'distortion.none'
    if model not in ('distortion.none', 'distortion.brown_conrady'):
        raise ValueError('unsupported_color_distortion')
    distortion = coeffs if model == 'distortion.brown_conrady' else np.zeros(5)
    normalized = cv2.undistortPoints(np.column_stack((xs, ys)).astype(float), k, distortion)
    rays = np.column_stack((normalized.reshape(-1, 2), np.ones(len(xs))))
    denom = rays @ np.asarray(depth_from_color['z_row'])
    if np.any(denom <= 0) or not np.isfinite(denom).all():
        raise ValueError('invalid_depth_to_color_geometry')
    z = (depth[ys, xs] - depth_from_color['z_translation_m']) / denom
    points = rays * z[:, None]
    center = points.mean(axis=0)
    _, spread, vectors = np.linalg.svd(points - center, full_matrices=False)
    normal = vectors[-1]
    rms = float(np.sqrt(np.mean(((points - center) @ normal) ** 2)))
    if spread[1] / np.sqrt(len(points)) < .002 or rms > .003:
        raise ValueError('target_plane_not_well_observed')
    alignment = normal @ axis
    if abs(alignment) < .15:
        raise ValueError('target_plane_nearly_parallel_to_ray')
    distance = float((normal @ (center - origin)) / alignment)
    if not 0 < distance <= .4:
        raise ValueError('target_intersection_outside_range')
    point = origin + distance * axis
    pixel = project([point], intrinsics)[0]
    if not in_view(pixel, depth.shape[1], depth.shape[0], margin=2):
        raise ValueError('target_intersection_out_of_view')
    u, v = np.rint(pixel).astype(int)
    if not mask[v, u]:
        raise ValueError('target_intersection_outside_selection')
    support = color_depth_patch(depth, u, v, intrinsics, depth_from_color)
    if len(support) < 7 or abs(np.median(support) - point[2]) > .005:
        raise ValueError('target_intersection_depth_unconfirmed')
    return {
        'target_plane_distance_m': distance,
        'intersection_px': pixel.tolist(),
        'plane_rms_m': rms,
        'support_count': len(support),
        'approach_path_observed': False,
        'usable_for_action': False,
    }
