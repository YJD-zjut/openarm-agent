"""Shared local sections from visible metric samples. No simulator object access."""
import numpy as np


def sections(points, opening, *, band_depth=0.010):
    # Rotate into caller's support frame before calling.
    p = points[np.isfinite(points).all(1)]
    if len(p) < 80:
        raise ValueError("depth_sparse")
    high = np.percentile(p[:, 2], 98)
    top = p[p[:, 2] > high - band_depth]
    if len(top) < 25:
        raise ValueError("no_upper_samples")
    xy = top[:, :2]
    _, basis = np.linalg.eigh(np.cov(xy.T))
    longitudinal = basis[:, 1]
    if longitudinal[0] < 0:
        longitudinal = -longitudinal
    perp = np.array([-longitudinal[1], longitudinal[0]])
    R = np.stack([longitudinal, perp], axis=1)
    local = xy @ R
    lo, hi = np.percentile(local, [1, 99], axis=0)
    origin = R @ ((lo + hi) * 0.5)
    out = []
    # Separated opposing bands with a clear central void permit a local edge pinch.
    for a in [np.array([0.0, 1.0]), np.array([1.0, 0.0])]:
        t = (xy - origin) @ a
        inner = t[np.abs((xy - origin) @ np.array([a[1], -a[0]])) < 0.012]
        if len(inner) < 12:
            continue
        for direction in [1, -1]:
            side = inner * direction
            far = np.percentile(side, 98)
            edge = side[side > far - 0.021]
            if (
                far > opening / 2
                and len(edge) >= 6
                and np.mean(abs(inner) < 0.018) < 0.10
                and np.min(side) < -0.024
            ):
                out.append(
                    dict(
                        kind="rim",
                        xy=origin + a * direction * (far - 0.007),
                        axis=a,
                        width=float(np.ptp(edge)),
                        z=high,
                    )
                )
    for u in [0.5, 0.32, 0.68]:
        x = lo[0] + u * (hi[0] - lo[0])
        band = local[abs(local[:, 0] - x) < 0.012, 1]
        if len(band) < 20:
            continue
        left, right = np.percentile(band, [1, 99])
        if 0.008 < right - left < opening - 0.005:
            out.append(
                dict(
                    kind="section",
                    xy=R @ [x, (left + right) / 2],
                    axis=perp,
                    width=float(right - left),
                    z=high,
                )
            )
    return origin, high, out
