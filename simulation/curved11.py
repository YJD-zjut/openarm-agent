"""Optional local circular support fits from each independent depth map."""
import cv2
from local11 import LocalBody, LocalTask, np, axes, half, table


def fit(p):
    c = np.linalg.lstsq(np.c_[2 * p, np.ones(len(p))], (p * p).sum(1), rcond=None)[0][
        :-1
    ]
    d = np.linalg.norm(p - c, axis=1)
    r = np.median(d)
    return c, r, np.percentile(abs(d - r), 95)


def curve(points):
    p = (points - table) @ axes
    p[:, 2] -= half[2]
    p = p[(p[:, 2] > 0.008) & (p[:, 2] < 0.14)]
    if len(p) < 200:
        return
    h = np.percentile(p[:, 2], 98)
    c, r, err = fit(p)
    yaw = 0.0
    if err < 0.002 and abs(h - 2 * r) < 0.008 and abs(c[2] - r) < 0.008:
        xy = c[:2]
        span = [2 * r] * 2
        kind = "radial"
    else:
        xy = p[p[:, 2] > h - 0.01, :2]
        if len(xy) < 80:
            return
        a = np.linalg.eigh(np.cov(xy.T))[1][:, 1]
        b = np.array([-a[1], a[0]])
        lo, hi = np.percentile(xy @ a, [1, 99])
        u = (lo + hi) / 2
        w = p[abs(p[:, :2] @ a - u) < 0.009]
        if len(w) < 60 or hi - lo < 1.6 * h:
            return
        c, r, err = fit(np.c_[w[:, :2] @ b, w[:, 2]])
        if err > 0.0025 or abs(c[1] - r) > 0.005 or abs(h - 2 * r) > 0.005:
            return
        xy = u * a + c[0] * b
        span = [hi - lo, 2 * r]
        yaw = float(np.arctan2(a[1], a[0]))
        kind = "slice"
    if not 0.036 <= 2 * r <= 0.078:
        return
    return dict(
        top=(table + axes @ [*xy, h + half[2]]).tolist(),
        span=list(map(float, span)),
        yaw=yaw,
        height=float(h),
        edge=False,
        fit=kind,
        p95_m=float(err),
    )


class CurvedBody(LocalBody):
    def __init__(self, cfg):
        super().__init__(cfg)
        self.step(cfg.get("settle11", 0))

    def locate(self, snapshot_id, camera, query, box):
        r = super().locate(snapshot_id, camera, query, box)
        v = self.view(camera)
        _, m = self.scene.measure(v, query, box, self.run)
        x = curve(v.xyz[m & v.valid])
        if x and not r["estimate"]["edge"]:
            self.memo[r["id"]] = (snapshot_id, x)
            r.update(
                estimate=x,
                central_widths_m=[x["span"][1]],
                uncertainty="local radial fit; hidden surfaces unverified",
            )
        return r

    def orientations(self, item):
        if not item.get("fit"):
            return super().orientations(item)
        self.insertion = min(0.01, item["height"] - 0.040)
        if self.insertion < 0.001:
            raise ValueError("insufficient_clearance")
        self.grasp_height = item["height"] + 0.01 - self.insertion
        return [0, 180] if item["fit"] == "slice" else [90, 0, -90, -180]

    def inspect_scene(self):
        selected = super().inspect_scene()
        if not self.focus or not self.focus.get("fit"):
            return selected
        for cam in selected:
            v = self.view(cam)
            h = (v.xyz - table) @ axes[:, 2] - half[2]
            n, l, stats, _ = cv2.connectedComponentsWithStats(
                (v.valid & (h > 0.008) & (h < 0.14)).astype("uint8")
            )
            hits = []
            for i in range(1, n):
                a, b, w, t, k = stats[i]
                if k < 200 or min(a, b, l.shape[1] - a - w, l.shape[0] - b - t) < 2:
                    continue
                x = curve(v.xyz[l == i])
                if (
                    x
                    and x["fit"] == self.focus["fit"]
                    and np.linalg.norm(np.subtract(x["top"], self.focus["top"])) < 0.009
                    and max(abs(np.subtract(x["span"], self.focus["span"]))) < 0.009
                ):
                    hits.append(x)
            selected[cam] = hits[0] if len(hits) == 1 else None
        return selected


class CurvedTask(LocalTask):
    sim_class = CurvedBody
