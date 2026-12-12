from model import *


def capture(m, d, r, n):
    k = K[n]
    c = d.camera(n)
    T = pose(c.xpos, c.xmat.reshape(3, 3) @ np.diag([1, -1, -1]))
    r.disable_depth_rendering()
    r.update_scene(d, camera=n)
    rgb = r.render()
    r.enable_depth_rendering()
    z = r.render()
    r.disable_depth_rendering()
    z[z > 3] = 0
    return rgb, z, T


def project(z, T, k):
    y, x = np.indices(z.shape)
    local = np.stack(
        ((x + 0.5 - k["ppx"]) * z / k["fx"], (y + 0.5 - k["ppy"]) * z / k["fy"], z),
        axis=2,
    )
    return local @ T[:3, :3].T + T[:3, 3]


def detect(frame, n="d415"):
    rgb, z, T = frame
    r, g, b = rgb.astype(float).transpose(2, 0, 1)
    mask = (r > 45) & (r > 1.8 * g) & (r > 1.8 * b) & (z > 0)
    from scipy.ndimage import label

    labels, count = label(mask)
    if not count:
        return None
    points = project(z, T, K[n])[
        labels == (1 + np.argmax(np.bincount(labels.ravel())[1:]))
    ]
    if len(points) < 120:
        return None
    local = (points - table) @ axes
    high = np.percentile(local[:, 2], 90)
    top = local[abs(local[:, 2] - high) < 0.0025]
    if len(top) < 70:
        return None
    xy = top[:, :2]

    def rectangle(a):
        R = Rotation.from_euler("z", a).as_matrix()[:2, :2]
        l, h = np.percentile(xy @ R, [0.5, 99.5], axis=0)
        return np.prod(h - l), a, R @ ((l + h) / 2), h - l

    _, a, center, span = min(
        rectangle(a) for a in np.linspace(-np.pi / 4, np.pi / 4, 91)
    )
    return dict(
        top=(table + axes @ np.r_[center, high]).tolist(),
        yaw=float(a),
        span=span.tolist(),
        pixels=len(top),
    )
