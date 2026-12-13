"""Appearance initialized on a unique depth fit. No access to replay or simulator state."""
from curved11 import fit
from scipy.optimize import least_squares
from temporal12 import detect, project, axes, half, table, K, np, cv2


class Track:
    def __init__(self):
        self.reference = None

    def observe(self, rgb, z, T, name):
        p = project(z, T, K[name])
        h = (p - table) @ axes[:, 2] - half[2]
        color = rgb.astype(float)
        color /= np.maximum(np.linalg.norm(color, axis=2, keepdims=True), 1)
        valid = (z > 0) & np.isfinite(z) & (h > 0.008) & (h < 0.14)
        if self.reference is None:
            items = detect(z, T, name)
            if len(items) != 1:
                return []
            top = items[0]["top"]
            mask = valid & (np.linalg.norm(p - top, axis=2) < 0.017)
            if mask.sum() < 60:
                return []
            self.reference = np.median(color[mask], axis=0)
            self.size = items[0]["span"][0]
        mask = valid & (np.linalg.norm(color - self.reference, axis=2) < 0.20)
        n, l, stats, _ = cv2.connectedComponentsWithStats(mask.astype("uint8"))
        hits = []
        for i in range(1, n):
            x, y, w, t, k = stats[i]
            if k < 400:
                continue
            edge = min(x, y, l.shape[1] - x - w, l.shape[0] - y - t) < 2
            cloud = p[l == i]
            sample = cloud[:: max(1, k // 600)]
            c, r, err = fit(sample)
            if abs(2 * r - self.size) > 0.012:
                continue

            def residual(center):
                return np.linalg.norm(sample - center, axis=1) - self.size / 2

            opt = least_squares(residual, c, loss="soft_l1", f_scale=0.0005)
            p95 = np.percentile(abs(opt.fun), 95)
            if p95 > 0.002 or np.linalg.cond(opt.jac) > 8:
                continue
            hits.append(
                dict(
                    center=opt.x.tolist(),
                    span=[self.size] * 2,
                    p95_m=float(p95),
                    edge=bool(edge),
                    pixels=int(k),
                )
            )
        return hits
