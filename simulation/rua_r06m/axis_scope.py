"""Optional necessary horizontal bounds, not a solver or permission check."""
from math import hypot, isfinite
from .reach_band import wrist_bands


def axis_scope(g):
    # Rotation about Base Z preserves the length of the horizontal wrist offset.
    # |tcp_i - shoulder_i| <= |wrist_i - shoulder_i| + |offset_i| <= B + L.
    # Dropping vertical reach makes this valid even if the tabletop slopes.
    if wrist_bands(g) is None:
        return None
    x,y = g['requested_xy']
    sx,sy,_ = g['shoulder_axis_point']
    u,v,_ = g['base_wrist_offset_m']
    span = float(g['shoulder_to_wrist_upper_bound']) + hypot(u,v)
    excess = [abs(float(a)-float(b))-span for a,b in ((x,sx),(y,sy))]
    if not all(map(isfinite,excess)):
        return None
    return dict(base_xy_excess_m=excess,
                meaning='Positive X excess: changing only Y or height cannot meet the nominal wrist bound. '
                        'Positive Y excess: analogous for X. Fixed tilt, any Base-Z yaw. '
                        'Nonpositive does not imply a solution. Exact geometry, not a solver tolerance or action gate.')
