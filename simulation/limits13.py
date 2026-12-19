"""Panda top-down motion. Metres. Only calibrated simulation mounts."""
import numpy as np


def support(d):
    z = d["agentview_z"]
    t = d["agentview_T"]
    k = d["agentview_K"]
    y, x = np.indices(z.shape)
    h = (
        z
        * (
            t[2, 0] * (x - k[0, 2]) / k[0, 0]
            + t[2, 1] * (y - k[1, 2]) / k[1, 1]
            + t[2, 2]
        )
        + t[2, 3]
    )
    flat = (np.hypot(*np.gradient(h)) < 0.0007) & np.isfinite(h) & (z > 0) & (z < 2)
    bins, count = np.unique(np.round(h[flat] / 0.005), return_counts=True)
    if not len(count) or max(count) < 10000:
        raise ValueError("support_unknown")
    return float(bins[count.argmax()] * 0.005)


def bounds(base, surface, *, upper=None):
    if not np.isfinite([base, surface]).all() or abs(base - surface) > 0.025:
        raise ValueError("mount_support_disagreement")
    # Preserve original mount-relative envelope. Panda pad bottom
    # .0524+.056-.015+.008-.097=.0044 m. Allow mesh, tracking and depth margin.
    high=base+.438 if upper is None else float(upper)
    if not np.isfinite(high) or high<=max(base-.012,surface+.015):raise ValueError('invalid upper reach')
    return max(base - 0.012, surface + 0.015),high


def check(x, base, surface, *, upper=None):
    lo, hi = bounds(base, surface,upper=upper)
    if not lo <= x[2] <= hi:
        raise ValueError("outside_body_or_support_clearance")


def preflight(start, points, base, surface, *, upper=None):
    """Necessary waypoint conditions only. Recheck actual state in the worker."""
    prior = np.asarray(start)
    for target in points:
        target = np.asarray(target)
        if any(p.shape != (3,) or not np.isfinite(p).all() for p in (prior, target)):
            raise ValueError("invalid_endpoint")
        check(target, base, surface,upper=upper)
        if np.linalg.norm(target - prior) > 0.5:
            raise ValueError("segment_exceeds_500mm")
        prior = target
