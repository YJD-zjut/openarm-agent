"""Necessary radial interval for a fixed-tilt base-Z yaw family. Descriptive only."""
from math import hypot, isfinite, sqrt
from numbers import Real


def wrist_bands(g):
    if g.get('frame') != 'base' or g.get('units') != 'm':
        return None
    try:
        sx, sy, sz = g['shoulder_axis_point']
        x, y = g['requested_xy']
        high, low = g['high_low_tcp_z']
        # TCP-local wrist offset must first be expressed in Base. Its Z
        # component cannot be inferred from its norm or TCP-local Z alone.
        u, v, w = g['base_wrist_offset_m']
        b = g['shoulder_to_wrist_upper_bound']
        if not all(isinstance(t, Real) and not isinstance(t, bool) and isfinite(t)
                   for t in (sx, sy, sz, x, y, high, low, u, v, w, b)) or b <= 0:
            return None
        sx, sy, sz, x, y, high, low, u, v, w, b = map(float, (sx, sy, sz, x, y, high, low, u, v, w, b))
        radius, lever = hypot(x-sx, y-sy), hypot(u, v)
        if not all(map(isfinite, (radius, lever))):
            return None

        def band(z):
            dz = abs(z + w - sz)
            if not isfinite(dz):
                raise ValueError
            if dz > b:
                return dict(vertical_excess_m=dz-b, radius_interval_m=None)
            # min wrist distance over yaw = hypot(radius-lever, dz).
            reach = sqrt((b-dz)*(b+dz))
            if not isfinite(reach+lever):
                raise ValueError
            lo, hi = max(0., lever-reach), lever+reach
            return dict(radius_interval_m=[lo, hi], signed_margin_m=min(radius-lo, hi-radius))

        return dict(shoulder_xy_m=[sx, sy], requested_radius_m=radius,
                    high=band(high), low=band(low),
                    scope='Base XY distance to shoulder. Fixed height and tilt, continuous yaw, nominal only. '
                          'Null interval: vertical span exceeds bound. Inside does not prove IK, common yaw, path or support. '
                          'Near-boundary differences subject to solver tolerance.')
    except (KeyError, TypeError, ValueError, OverflowError):
        return None
