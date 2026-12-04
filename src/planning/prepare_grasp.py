"""Geometry-only preparation for a vertical grasp of the tabletop 50 mm cube."""
import cv2
import numpy as np

from perception.cube50_pose import estimate_tabletop_cube50, estimate_top_square_orientation
from planning.standard_top_down_grasp import bounds, generate_template, vector


def backproject_target(depth, rgbd, polygon):
    """Deproject an interior target patch. Returned points are in D435 optical meters."""
    intr = rgbd['intrinsics']
    expected = (intr['height'], intr['width'])
    points = np.asarray(polygon, dtype=float)
    if (depth.shape != expected or points.ndim != 2 or points.shape[1] != 2
            or len(points) < 3 or not np.isfinite(points).all()
            or np.any(points < 0) or np.any(points >= expected[::-1])):
        raise ValueError('invalid_target_patch')
    fx, fy, cx, cy = vector([intr[k] for k in ('fx', 'fy', 'ppx', 'ppy')], 4, 'intrinsics')
    if min(fx, fy) <= 0 or np.any(intr['coeffs']):
        raise ValueError('unsupported_color_intrinsics')
    mask = np.zeros(expected, np.uint8)
    cv2.fillPoly(mask, [np.rint(points).astype(np.int32)], 1)
    y, x = np.nonzero(mask)
    ray = np.column_stack(((x-cx)/fx, (y-cy)/fy, np.ones(len(x))))
    geometry = rgbd['depth_from_color']
    scale = ray @ vector(geometry['z_row'], 3, 'depth_from_color.z_row')
    raw = depth[y, x]
    valid = np.isfinite(raw) & (raw > 0) & (scale > .01)
    if valid.sum() < 120 or valid.mean() < .5:
        raise ValueError('insufficient_aligned_target_depth')
    z = (raw[valid] - geometry['z_translation_m']) / scale[valid]
    if not np.isfinite(z).all() or np.any(z <= 0):
        raise ValueError('invalid_color_optical_depth')
    return ray[valid] * z[:, None]


def prepare_grasp(points_base, cfg, *, revision, geometry_verified):
    """Return preview poses and a descent audit. This function never authorizes execution."""
    blocked = {'status': 'observe', 'revision': revision, 'execution_authorized': False}
    if geometry_verified is not True or not revision:
        return {**blocked, 'reason': 'current_camera_to_base_geometry_unverified'}
    if cfg.get('physical_jaw_geometry_verified') is not True:
        return {**blocked, 'reason': 'physical_jaw_geometry_unverified'}
    try:
        margin = float(cfg['minimum_jaw_clearance_m'])
        uncertainty = float(cfg['horizontal_placement_uncertainty_m'])
        gap = float(cfg['measured_inner_opening_m'])
        if not all(np.isfinite(x) and x > 0 for x in (margin, uncertainty, gap)):
            raise ValueError('invalid_jaw_clearance_inputs')
        table_z = float(cfg['table_z_m'])
        normal = np.array([0., 0., 1.])
        cube = estimate_tabletop_cube50(points_base, normal, -table_z)
        axes, yaw_uncertainty, quality = estimate_top_square_orientation(points_base, normal, -table_z)
        size = float(cfg['block_size_m'])
        top_z = table_z + float(cube.quality['top_height_above_plane_m'])
        center = vector(cube.center_base_xyz, 3, 'cube center')
        yaw = np.degrees(np.arctan2(axes[1, 0], axes[0, 0]))
        current_y = vector(cfg['current_closing_axis_base'], 3, 'current closing axis')
        if np.linalg.norm(current_y[:2]) < .1:
            raise ValueError('current_closing_axis_nearly_vertical')
        available = [yaw + angle for angle in (0, 90, 180, 270)]
        yaw = max(available, key=lambda angle: current_y[:2] @ [np.cos(np.radians(angle)), np.sin(np.radians(angle))])
        # Window includes footprint size variation, yaw uncertainty and centering error.
        width = max(size, *quality['top_footprint_size_m'])
        angle = np.radians(min(45, yaw_uncertainty))
        half = width * (np.cos(angle) + np.sin(angle)) / 2 + uncertainty
        if gap / 2 - half < margin:
            raise ValueError('insufficient_measured_jaw_opening')
        template = generate_template({**cfg, 'block_center_xy_m': center[:2].tolist(),
                                      'closing_axis_base_yaw_deg': float(yaw)})
        poses = template['key_poses']
        if poses['pregrasp']['contact_center_base_m'][2] <= top_z:
            raise ValueError('pregrasp_contact_height_below_cube_top')
        # Boxes represent the complete open fingers, relative to the physical contact center.
        left, right = [bounds(cfg[k], 3, k) for k in ('left_finger_box_m', 'right_finger_box_m')]
        if left[1, 0] < half + margin or right[1, 1] > -half - margin:
            raise ValueError('finger_descent_overlaps_cube')
        return {'status': 'preview', 'revision': revision, 'execution_authorized': False,
                'cube_top_z_m': top_z, 'cube_quality': quality,
                'closing_axis_base_yaw_deg': float(yaw), 'jaw_clearance_per_side_m': min(left[1, 0], -right[1, 1], gap/2)-half,
                'key_poses': poses, 'descent': template['segments']['pregrasp_to_grasp'],
                'path_status': 'requires_IK_full_robot_scene_and_onsite_review'}
    except (ValueError, KeyError, TypeError, cv2.error) as error:
        return {**blocked, 'reason': str(error)}


def preview_from_rgbd(depth, rgbd, polygon, cfg, *, revision, paired_revision,
                      camera_to_base, geometry_verified):
    """Bind target RGB-D samples and the reviewed optical-to-base transform."""
    blocked = {'status': 'observe', 'revision': revision, 'execution_authorized': False}
    try:
        cloud = backproject_target(depth, rgbd, polygon)
        evidence = {'valid_points': len(cloud), 'median_optical_depth_m': float(np.median(cloud[:, 2]))}
        if not revision or paired_revision != revision:
            return {**blocked, **evidence, 'reason': 'rgbd_or_robot_revision_unpaired'}
        color_ms, depth_ms = (rgbd[k] for k in ('color_timestamp_ms', 'depth_timestamp_ms'))
        if (rgbd['color_timestamp_domain'] != rgbd['depth_timestamp_domain']
                or not np.isfinite([color_ms, depth_ms]).all() or abs(color_ms-depth_ms) > 25):
            return {**blocked, **evidence, 'reason': 'rgbd_timestamps_inconsistent'}
        if geometry_verified is not True:
            return {**blocked, **evidence, 'reason': 'current_camera_to_base_geometry_unverified'}
        transform = np.asarray(camera_to_base, dtype=float)
        if (transform.shape != (4,4) or not np.isfinite(transform).all()
                or not np.allclose(transform[3], [0,0,0,1])
                or not np.allclose(transform[:3,:3].T @ transform[:3,:3], np.eye(3), atol=1e-6)
                or not np.isclose(np.linalg.det(transform[:3,:3]), 1)):
            raise ValueError('invalid_optical_to_base_transform')
        base = cloud @ transform[:3,:3].T + transform[:3,3]
        return {**evidence, **prepare_grasp(base, cfg, revision=revision, geometry_verified=True)}
    except (ValueError, KeyError, TypeError, cv2.error) as error:
        return {**blocked, 'reason': str(error)}



def assess_grasp_readiness(preview, current_tcp, *, revision, limits):
    """Compare measured TCP to a grasp pose derived from verified two-jaw geometry."""
    result = {'revision': revision, 'two_jaw_geometry_verified': False,
              'ready_to_close': False}
    if not revision or preview.get('revision') != revision:
        return {**result, 'reason': 'grasp_readiness_revision_mismatch'}
    if preview.get('status') != 'preview' or 'key_poses' not in preview:
        return {**result, 'reason': preview.get('reason', 'two_jaw_geometry_unverified')}
    current = np.asarray(current_tcp, dtype=float)
    planned = np.asarray(preview['key_poses']['grasp']['tcp_matrix'], dtype=float)
    for pose in (current, planned):
        if (pose.shape != (4, 4) or not np.isfinite(pose).all()
                or not np.allclose(pose[3], [0, 0, 0, 1])
                or not np.allclose(pose[:3,:3].T @ pose[:3,:3], np.eye(3), atol=1e-6)
                or not np.isclose(np.linalg.det(pose[:3,:3]), 1)):
            return {**result, 'reason': 'invalid_grasp_pose'}
    if not isinstance(limits, dict):
        return {**result, 'reason': 'grasp_readiness_limits_missing'}
    try:
        translation = vector(limits['position_tcp_m'], 3, 'readiness limits')
        angle_limit = float(limits['rotation_deg'])
    except (KeyError, ValueError, TypeError):
        return {**result, 'reason': 'invalid_grasp_readiness_limits'}
    if min(translation) <= 0 or not np.isfinite(angle_limit) or not 0 < angle_limit < 90:
        return {**result, 'reason': 'invalid_grasp_readiness_limits'}
    R = planned[:3,:3]
    error = R.T @ (current[:3,3] - planned[:3,3])
    angle = float(np.degrees(np.arccos(np.clip((np.trace(R.T @ current[:3,:3])-1)/2, -1, 1))))
    ready = bool(np.all(np.abs(error) <= translation) and angle <= angle_limit)
    return {**result, 'two_jaw_geometry_verified': True, 'ready_to_close': ready,
            'error_grasp_frame_mm': (error*1000).tolist(), 'rotation_error_deg': angle,
            'reason': None if ready else 'not_in_closing_region'}

def preview_recovered_top(image, depth, rgbd, bbox, cfg, *, revision, camera_to_base,
                          geometry_verified, current_tcp=None):
    """Recover a square from sparse RGB-D and produce an explicitly read-only preview."""
    from perception.sparse_cube_top import recover_top
    from planning.standard_top_down_grasp import fixed_rotation

    report = {'status': 'observe', 'revision': revision, 'execution_authorized': False,
              'geometry_verified': geometry_verified is True}
    try:
        color, dep = (rgbd[k] for k in ('color_timestamp_ms', 'depth_timestamp_ms'))
        if (not revision or rgbd['color_timestamp_domain'] != rgbd['depth_timestamp_domain']
                or not np.isfinite([color, dep]).all() or abs(color-dep) > 25):
            raise ValueError('rgbd_timestamps_inconsistent')
        camera_to_base = np.asarray(camera_to_base, dtype=float)
        if (camera_to_base.shape != (4,4) or not np.isfinite(camera_to_base).all()
                or not np.allclose(camera_to_base[3], [0,0,0,1])
                or not np.allclose(camera_to_base[:3,:3].T @ camera_to_base[:3,:3], np.eye(3), atol=1e-6)
                or not np.isclose(np.linalg.det(camera_to_base[:3,:3]), 1)):
            raise ValueError('invalid_optical_to_base_transform')
        face, support_camera = recover_top(image, depth, rgbd, bbox, camera_to_base)
        report['recovered_top'] = face
        if not face['size_consistent']:
            raise ValueError('top_face_depth_conflicts_with_50mm_cube')
        R, t = camera_to_base[:3,:3], camera_to_base[:3,3]
        corners = np.asarray(face['corners_camera_m']) @ R.T + t
        top = corners.mean(axis=0)
        edge = corners[1]-corners[0]
        yaw = np.degrees(np.arctan2(edge[1],edge[0]))
        rotation = fixed_rotation(cfg['approach_axis_tcp'],cfg['closing_axis_tcp'],yaw)
        center = top - [0,0,cfg['block_size_m']/2]
        # Preserve the physical distinction between a contact-center pose and a TCP goal.
        heights = {'pregrasp':cfg['pregrasp_contact_height_above_table_m']-cfg['block_size_m']/2,
                   'grasp':0., 'lift':cfg['lift_contact_height_above_table_m']-cfg['block_size_m']/2}
        poses = {}
        for name, height in heights.items():
            pose = np.eye(4)
            pose[:3,:3], pose[:3,3] = rotation, center + [0,0,height]
            poses[name] = pose.tolist()
        report.update(candidate_cube_center_base_m=center.tolist(), candidate_top_base_m=top.tolist(),
                      candidate_contact_center_poses_base=poses, tcp_poses=None,
                      path_status='not_checked_requires_measured_jaw_geometry_and_scene',
                      reason='current_camera_to_base_geometry_unverified' if not geometry_verified
                      else 'physical_jaw_geometry_unverified')
        if geometry_verified and cfg.get('physical_jaw_geometry_verified') is True:
            report.update(prepare_grasp(support_camera @ R.T + t, cfg, revision=revision, geometry_verified=True))
    except (ValueError, KeyError, TypeError, cv2.error) as error:
        report['reason'] = str(error)
    report['grasp_readiness'] = assess_grasp_readiness(
        report, current_tcp, revision=revision, limits=cfg.get('grasp_readiness_limits'))
    return report


def preview_shared_plane_top(corners_px, intrinsics, plane_point_camera_m,
                             plane_normal_camera, *, revision, block_size_m=.05, corner_evidence=None):
    """Use a transferred D415 plane and D435 image rays for a read-only target."""
    result = {'status': 'observe', 'revision': revision, 'execution_authorized': False,
              'reason': 'shared_plane_to_robot_base_unverified'}
    try:
        corners = np.asarray(corners_px, dtype=float)
        image_size = np.array([intrinsics['width'], intrinsics['height']])
        if (not revision or corners.shape != (4, 2) or not np.isfinite(corners).all()
                or not cv2.isContourConvex(corners.astype(np.float32))):
            raise ValueError('invalid_shared_plane_face_pixels')
        outside = np.any((corners < 0) | (corners >= image_size), axis=1)
        if corner_evidence is None:
            if outside.any():
                raise ValueError('offscreen_face_requires_inference_evidence')
        else:
            if (len(corner_evidence) != 4 or any(
                    tag not in ('observed', 'occluded_inferred', 'offscreen_inferred')
                    or bool(off) != (tag == 'offscreen_inferred')
                    for tag, off in zip(corner_evidence, outside))):
                raise ValueError('invalid_face_inference_evidence')
            result['corner_evidence'] = list(corner_evidence)
        fx, fy, cx, cy = vector([intrinsics[k] for k in ('fx', 'fy', 'ppx', 'ppy')], 4, 'intrinsics')
        if min(fx, fy) <= 0 or np.any(intrinsics['coeffs']):
            raise ValueError('unsupported_color_intrinsics')
        point = vector(plane_point_camera_m, 3, 'plane point')
        normal = vector(plane_normal_camera, 3, 'plane normal')
        length = np.linalg.norm(normal)
        if length < 1e-8:
            raise ValueError('invalid_shared_plane_normal')
        normal /= length
        rays = np.column_stack(((corners[:,0]-cx)/fx, (corners[:,1]-cy)/fy, np.ones(4)))
        denominator = rays @ normal
        if np.any(np.abs(denominator) < .05):
            raise ValueError('shared_plane_rays_nearly_parallel')
        z = (point @ normal) / denominator
        if np.any(z <= 0):
            raise ValueError('shared_plane_behind_camera')
        xyz = rays * z[:,None]
        edges = np.linalg.norm(xyz - np.roll(xyz, 1, axis=0), axis=1)
        result.update(corners_camera_m=xyz.tolist(),
                      top_center_camera_m=xyz.mean(axis=0).tolist(),
                      edge_lengths_mm=(edges*1000).tolist())
        if np.any(np.abs(edges-block_size_m) > .008):
            result['reason'] = 'shared_plane_cube_size_inconsistent'
        else:
            result['status'] = 'optical_preview'
    except (KeyError, TypeError, ValueError, cv2.error) as error:
        result['reason'] = str(error)
    return result
