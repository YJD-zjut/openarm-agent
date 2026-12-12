"""Explicit box hypotheses. Only the legacy profile is commissioned for live writes."""
import numpy as np
from .manager import pose

LEGACY_ID = 'current_target_red_cube'
LEGACY_SIDE_M = .05


def box_from_top(surface, dimensions_m, *, object_id, frame):
    dims = np.asarray(dimensions_m, float)
    if dims.shape != (3,) or not np.isfinite(dims).all() or min(dims) <= 0:
        raise ValueError('invalid_box_dimensions')
    if not object_id or not frame:
        raise ValueError('missing_box_identity')
    top, n, x = (np.asarray(surface[k], float) for k in
                 ('top_center_base_m', 'normal_base', 'major_axis_base'))
    if any(v.shape != (3,) for v in (top,n,x)):
        raise ValueError('invalid_surface_vectors')
    t = np.eye(4)
    t[:3,:3] = np.c_[x, np.cross(n,x), n]
    t[:3,3] = top - dims[2]/2*n
    return dict(id=object_id, header=dict(frame_id=frame), pose=pose(t),
                primitives=[dict(type=1, dimensions=dims.tolist())],
                primitive_poses=[pose(np.eye(4))], operation=0)


def commissioned_cube(surface):
    return box_from_top(surface, [LEGACY_SIDE_M]*3, object_id=LEGACY_ID, frame='world')
