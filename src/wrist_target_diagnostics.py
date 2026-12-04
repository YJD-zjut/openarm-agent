"""Revision-bound, read-only target-plane measurements for the wrist camera."""
from collections import OrderedDict
import json
from pathlib import Path

import cv2
import numpy as np

from wrist_grounding import estimate_target_plane_range
from wrist_red_surface import find_red_plane_mask


class WristTargetDiagnostics:
    def __init__(self, candidate_path):
        review = json.loads(Path(candidate_path).read_text())
        transform = np.asarray(review['T_tcp_camera'], dtype=float)
        if (transform.shape != (4, 4) or not np.isfinite(transform).all()
                or not np.allclose(transform[3], [0, 0, 0, 1])
                or not np.allclose(transform[:3, :3].T @ transform[:3, :3], np.eye(3))
                or not np.isclose(np.linalg.det(transform[:3, :3]), 1)):
            raise ValueError('invalid diagnostic transform')
        self.tcp_camera_rotation = transform[:3, :3]
        camera_tcp = np.linalg.inv(transform)
        self.origin = camera_tcp[:3, 3]
        self.axis = camera_tcp[:3, 2]
        self.frames = OrderedDict()

    def remember(self, revision, captured_monotonic, depth, meta, *, state_paired, rgb=None, base_tcp=None):
        self.frames[revision] = (captured_monotonic, depth, meta, state_paired, rgb, base_tcp)
        self.frames.move_to_end(revision)
        while len(self.frames) > 8:
            self.frames.popitem(last=False)

    def measure(self, revision, selection, now_monotonic, *, selection_kind='polygon_px'):
        frame = self.frames.get(revision)
        if frame is None or not 0 <= now_monotonic - frame[0] <= 8.:
            raise LookupError('observation_revision_unavailable_or_expired')
        captured, depth, meta, state_paired, rgb, base_tcp = frame
        if not state_paired:
            raise ValueError('observation_joint_state_unpaired')
        if depth is None or not meta.get('depth_from_color'):
            raise ValueError('aligned_depth_unavailable')
        ts = [meta['depth_timestamp_ms'], meta['color_timestamp_ms']]
        if (meta['depth_timestamp_domain'] != meta['color_timestamp_domain']
                or any(t is None for t in ts) or not np.isfinite(ts).all()
                or abs(ts[0] - ts[1]) > 20.):
            raise ValueError('rgb_depth_timestamp_mismatch')
        if selection_kind == 'bbox_px':
            if rgb is None or base_tcp is None:
                raise ValueError('red_surface_context_unavailable')
            camera_rotation = np.asarray(base_tcp)[:3, :3] @ self.tcp_camera_rotation
            mask = find_red_plane_mask(rgb, depth, meta['intrinsics'], meta['depth_from_color'],
                                       selection, camera_rotation[2, :])
            contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            boundary = max(contours, key=cv2.contourArea)
            points = cv2.approxPolyDP(boundary, 2., True).reshape(-1, 2)
        elif selection_kind == 'polygon_px':
            points = np.asarray(selection, dtype=float)
            if (points.shape != (4, 2) or not np.isfinite(points).all()
                    or np.any(points < 0) or np.any(points > [depth.shape[1]-1, depth.shape[0]-1])):
                raise ValueError('invalid_target_polygon_px')
            points = np.rint(points).astype(np.int32)
            if not cv2.isContourConvex(points) or cv2.contourArea(points) < 50:
                raise ValueError('invalid_target_polygon_px')
            mask = np.zeros(depth.shape, dtype=np.uint8)
            cv2.fillConvexPoly(mask, points, 1)
        else:
            raise ValueError('unsupported_target_selection')
        result = estimate_target_plane_range(self.origin, self.axis, meta['intrinsics'],
                                             depth, meta['depth_from_color'], mask)
        return {
            **result, 'revision': revision, 'target_polygon_px': points.tolist(),
            'frame_age_ms': (now_monotonic - captured) * 1000,
            'received_unix_ns': meta['received_unix_ns'], 'selection_kind': selection_kind,
            'target_identity_confirmed': False,
            'extrinsic_status': 'candidate_not_enabled', 'mode': 'read_only_diagnostic',
            'distance_kind': 'tcp_positive_z_ray_to_selected_plane',
        }
