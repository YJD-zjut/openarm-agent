"""Visual region -> support geometry -> held-object/TCP place candidates.

Pure geometry. No defaults for contact clearances, execution policy or motion.
Uses the existing corrected RGB-D deprojection; plane residuals are reported,
not silently turned into an execution threshold.
"""
import numpy as np
from planning.prepare_grasp import backproject_target
from scene.manager import transform


def ee_pose_for_object_pose(base_object, tcp_object):
    return transform(base_object) @ np.linalg.inv(transform(tcp_object))


def attached_object_pose(base_tcp, tcp_object):
    return transform(base_tcp) @ transform(tcp_object)


def prepare_place(points_base, *, object_dimensions, tcp_object, heading_base,
                  support_normal_hint, clearance_m, preplace_offset_m, revision, center_uv_m=None):
    p = np.asarray(points_base, dtype=float)
    dims = np.asarray(object_dimensions, dtype=float)
    if (p.ndim != 2 or p.shape[1] != 3 or len(p) < 3 or not np.isfinite(p).all()
            or dims.shape != (3,) or not np.isfinite(dims).all() or np.any(dims <= 0)
            or not revision or not np.isfinite([clearance_m, preplace_offset_m]).all()
            or clearance_m < 0 or preplace_offset_m < 0):
        raise ValueError('invalid_place_geometry')
    center = p.mean(axis=0)
    _, singular, vt = np.linalg.svd(p-center, full_matrices=False)
    if singular[1] <= np.finfo(float).eps:
        raise ValueError('degenerate_support_region')
    normal = vt[-1]
    hint = np.asarray(support_normal_hint, dtype=float)
    if hint.shape != (3,) or not np.isfinite(hint).all() or np.linalg.norm(hint) == 0:
        raise ValueError('invalid_support_normal_hint')
    if normal @ hint < 0: normal = -normal
    x = np.asarray(heading_base, dtype=float)
    if x.shape != (3,) or not np.isfinite(x).all():
        raise ValueError('invalid_place_heading')
    x = x - normal * (normal @ x)
    if np.linalg.norm(x) <= np.finfo(float).eps:
        raise ValueError('place_heading_parallel_to_normal')
    x /= np.linalg.norm(x); y = np.cross(normal, x)
    # Region footprint containment uses the convex hull, not an axis-aligned box.
    from scipy.spatial import ConvexHull
    uv = np.c_[(p-center)@x, (p-center)@y]
    hull = ConvexHull(uv)
    corners = np.array([[sx*dims[0]/2, sy*dims[1]/2] for sx in (-1,1) for sy in (-1,1)])
    offset = np.zeros(2) if center_uv_m is None else np.asarray(center_uv_m, dtype=float)
    if offset.shape != (2,) or not np.isfinite(offset).all():
        raise ValueError('invalid_support_center')
    corners += offset
    contained = bool(np.all(corners @ hull.equations[:,:2].T + hull.equations[:,2] <= 0))
    center = center + offset[0]*x + offset[1]*y
    obj = np.eye(4); obj[:3,:3] = np.c_[x,y,normal]
    obj[:3,3] = center + normal*(dims[2]/2 + clearance_m)
    pre = obj.copy(); pre[:3,3] += normal*preplace_offset_m
    residual = (p-center) @ normal
    return {'status': 'preview' if contained else 'observe', 'execution_authorized': False,
            'reason': None if contained else 'object_footprint_outside_observed_region',
            'revision': revision, 'support_center_base_m': center.tolist(),
            'support_normal_base': normal.tolist(), 'support_rms_m': float(np.sqrt(np.mean(residual**2))),
            'observed_region_hull_uv_m': uv[hull.vertices].tolist(),
            'base_object': obj.tolist(), 'base_tcp': ee_pose_for_object_pose(obj,tcp_object).tolist(),
            'preplace_base_tcp': ee_pose_for_object_pose(pre,tcp_object).tolist(),
            'clearance_m': float(clearance_m), 'preplace_offset_m': float(preplace_offset_m),
            'planning_status': 'requires_attached_object_MoveIt_plan_and_correction_corridor_review'}


def prepare_place_from_rgbd(depth, rgbd, polygon, *, camera_to_base, revision,
                            paired_revision, **kwargs):
    if not revision or revision != paired_revision:
        raise ValueError('unpaired_place_observation')
    optical = backproject_target(depth, rgbd, polygon)
    t = transform(camera_to_base)
    points = optical @ t[:3,:3].T + t[:3,3]
    return prepare_place(points, revision=revision, **kwargs)
