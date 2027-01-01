"""Visible horizontal patches, tabletop support assumption. No object catalogue."""
from study import run, tools, deepcopy, spec, Sim, np, axes, half, table, K, put, HERE
from vision import project, Rotation
from scipy.ndimage import label, find_objects


def patches(frame, name, *, members=None):
    rgb, z, T = frame
    xyz = (project(z, T, K[name]) - table) @ axes
    h = xyz[:, :, 2] - half[2]
    gy, gx = np.gradient(h)
    mask = (
        (z > 0)
        & (h > 0.018)
        & (h < 0.18)
        & (np.abs(xyz[:, :, 0]) < half[0])
        & (np.abs(xyz[:, :, 1]) < half[1])
        & (np.hypot(gx, gy) < 0.00035)
    )
    lab, _ = label(mask)
    out = []
    for j, sl in enumerate(find_objects(lab), 1):
        ok = lab[sl] == j
        if ok.sum() < 80:
            continue
        points = xyz[sl][ok]
        height = float(np.median(points[:, 2]) - half[2])
        if np.ptp(points[:, 2]) > 0.003:
            continue
        xy = points[:, :2]

        def rect(deg):
            R = Rotation.from_euler("z", deg, degrees=True).as_matrix()[:2, :2]
            a = xy @ R
            lo, hi = a.min(0), a.max(0)
            return np.prod(hi - lo), deg, R @ ((hi + lo) / 2), hi - lo

        _, deg, c, span = min(rect(a) for a in range(-45, 45))
        if min(span) < 0.025 or max(span) > 0.22:
            continue
        ys, xs = sl
        if members is not None:
            y, x = np.nonzero(ok)
            members.append((y+ys.start,x+xs.start))
        out.append(
            dict(
                top=(table + axes @ np.r_[c, height + half[2]]).tolist(),
                height=height,
                span=span.tolist(),
                yaw=float(np.deg2rad(deg)),
                rgb=np.median(rgb[sl][ok], 0).tolist(),
                pixels=int(ok.sum()),
                uv=[(xs.start + xs.stop) / 2, (ys.start + ys.stop) / 2],
                edge=min(ys.start, xs.start, z.shape[0] - ys.stop, z.shape[1] - xs.stop)
                <= 2,
            )
        )
    return out


class Body(Sim):
    focus = None

    def inspect_scene(self):
        if getattr(self, "stamp", None) != self.snap:
            self.views = {n: patches(f, n) for n, f in self.frames.items()}
            self.stamp = self.snap
            put(self.run / (self.snap + ".surfaces.json"), self.views)

        def match(items):
            if self.focus is None:
                return None
            near = [
                x
                for x in items
                if not x["edge"]
                and np.linalg.norm(np.subtract(x["top"], self.focus["top"])) < 0.009
                and np.max(abs(np.sort(x["span"]) - np.sort(self.focus["span"])))
                < 0.009
            ]
            return near[0] if len(near) == 1 else None

        return {n: match(v) for n, v in self.views.items()}

    def association_center(self, item):
        return np.array(item["top"]) - axes[:, 2] * item["height"] / 2

    def arm_contact(self):
        # Safety only: no privileged pose or label in perception, IK or prompts.
        if self.latest is None or self.planner.allowed:
            raise ValueError("association_uncertain")
        ids = [
            k
            for k, a in self.layout.items()
            if np.linalg.norm(self.d.qpos[a : a + 3] - self.latest) < 0.017
        ]
        if len(ids) != 1:
            raise ValueError("association_uncertain")
        self.planner.allowed = ids[0]

    def orientations(self, item):
        if item["edge"] or not 0.046 <= item["height"] <= 0.075:
            raise ValueError("height_or_visibility_out_of_envelope")
        # TCP Y closes. Prefer the shorter observed width; leave opening margin.
        angles = [90, 0, -90, -180]
        w = lambda a: item["span"][0 if a % 180 else 1]
        usable = [a for a in angles if 0.036 <= w(a) <= 0.078]
        if not usable:
            raise ValueError("no_safe_width_36_to_78_mm")
        return sorted(usable, key=w)

    def preview(self, snapshot_id, view, index, destination=None):
        if not self.snap or self.snap != snapshot_id or self.planner.payload:
            raise ValueError("invalid_snapshot_or_loaded")
        if type(index) is not int or not 0 <= index < len(self.views[view]):
            raise ValueError("invalid_index")
        self.plans.clear()
        self.view_plans = {}
        self.focus = self.views[view][index]
        self.grasp_height = self.focus["height"]
        r = self.prepare_grasp_preview(
            item=self.focus, alternatives=True, destination=destination
        )
        if destination:
            r["options"].sort(
                key=lambda x: x["nominal_transport"] != "nominal_path_clear"
            )
        return r

    def projection(self, item, tcp):
        from plan import fk

        cam = tcp @ np.linalg.inv(fk(self.d)) @ self.frames["d435"][2]
        return self.project_patch(item, cam, self.cfg.get("predictor_bias_px", 0))

    @staticmethod
    def project_patch(item, cam, predictor_bias_px=0):
        """Pure camera projection, also usable for offline RGB-D checks."""
        a, b = np.array(item["span"]) / 2
        corners = np.array([[0, 0, 0], [a, b, 0], [-a, b, 0], [a, -b, 0], [-a, -b, 0]])
        pts = (
            item["top"]
            + corners @ Rotation.from_euler("z", item["yaw"]).as_matrix().T @ axes.T
        )
        v = (pts - cam[:3, 3]) @ cam[:3, :3]
        if min(v[:, 2]) <= 0:
            raise ValueError("behind_camera")
        k = K["d435"]
        return v[:, :2] / v[:, 2:] * [k["fx"], k["fy"]] + [
            k["ppx"],
            k["ppy"] + predictor_bias_px,
        ]

    def clearance(self, item, center, R):
        from model import pose

        if not self.cfg.get("predict09"):
            return 0.081
        for h in [0.081, 0.066, 0.055, 0.045]:
            px = (
                self.projection(item, pose(center + h * axes[:, 2], R))
                + self.monitor.bias
            )
            margin = float(min(px.min(), ([640, 480] - px).min()))
            self.log09(
                dict(
                    kind="candidate",
                    margin=margin,
                    rise=h,
                    bias=self.monitor.bias.tolist(),
                )
            )
            if margin >= 9:
                break
        return h

    def log09(self, x):
        with open(self.run / "prediction.jsonl", "a") as f:
            f.write(json.dumps(x) + "\n")

    def observe_alignment(self, item):
        from plan import fk

        if not self.cfg.get("predict09"):
            return
        p = self.projection(self.focus, fk(self.d))[0]
        v = self.frames["d435"][2]
        x = (np.array(item["top"]) - v[:3, 3]) @ v[:3, :3]
        k = K["d435"]
        uv = x[:2] / x[2] * [k["fx"], k["fy"]] + [k["ppx"], k["ppy"]]
        residual = uv - p
        before = self.monitor.bias.copy()
        event = self.monitor.update(residual) if self.cfg.get("learn09") else "fixed"
        self.log09(
            dict(
                kind="innovation",
                prior=p.tolist(),
                observed=uv.tolist(),
                before=before.tolist(),
                error=float(np.linalg.norm(residual - before)),
                event=event,
                after=self.monitor.bias.tolist(),
            )
        )


import json


class Monitor:
    """Only trusted, cross-checked stationary top surfaces supply innovations."""

    def __init__(self):
        self.bias = np.zeros(2)
        self.pending = None
        self.old = None

    def update(self, x):
        d = np.linalg.norm(x - self.bias)
        if self.old is not None:
            old, self.old = self.old, None
            if d <= 5:
                return "validated"
            self.bias = old
            return "rollback"
        if d < 7 or np.linalg.norm(x) > 40:
            self.pending = None
            return "retain" if d < 7 else "outside_domain"
        if self.pending is not None and np.linalg.norm(x - self.pending) < 5:
            self.old = self.bias
            self.bias = (self.pending + x) / 2
            self.pending = None
            return "provisional"
        self.pending = x
        return "watch"


from time import perf_counter
from agent import invoke

ROOT09 = HERE / "runs" / "desktop09"
# Full dimensions in mm, cylinder diameter first. Cases are private to initialization.
CASES = [
    ("red", "红色", "box", [50, 50, 50]),
    ("blue", "蓝色", "box", [56, 56, 56]),
    ("green", "绿色", "cylinder", [54, 53]),
    ("yellow", "黄色", "box", [88, 45, 52]),
    ("blue", "蓝色", "box", [94, 46, 55]),
    ("green", "绿色", "box", [106, 102, 51]),
]


class Episode:
    sim_class = Body

    def __init__(self, i, mode, monitor):
        self.i = i
        self.mode = mode
        self.monitor = monitor
        self.slot = ROOT09 / f"{mode}-{i}"
        self.slot.mkdir()

    def setup(self):
        i = self.i
        color, label, kind, size = CASES[i]
        rng = np.random.default_rng(9900 + i)
        objects = [
            [*rng.uniform([-0.009, -0.129, -0.25], [0.009, -0.112, 0.25]), color]
        ]
        dims = [[kind, [v / 1000 for v in size]]]
        if i in (2, 4):
            objects.insert(0, [0.064, 0.047, 0.13, "red"])
            dims.insert(0, ["box", [0.05] * 3])
        cfg = dict(
            objects=objects,
            shapes09=dims,
            window04=True,
            case=self.slot.name,
            seed=9900 + i,
            search_seed=3,
            free_yaw08=True,
            zone=[0.30, -0.09],
            predict09=self.mode != "plain",
            learn09=self.mode == "online",
            predictor_bias_px=24,
        )
        text = dict(type="string")
        num = dict(type="number")
        api = [deepcopy(tools[j]) for j in (0, 1, 4, 5)]
        api.extend(
            [
                spec(
                    "prepare_grasp_preview",
                    "按当前快照相机和水平表面列表的零基索引选定目标。桌上独立直立物体，适用顶高46–75 mm、至少一个观测宽度36–78 mm。可提供无偏航要求的后继桌面目标Base xy米，按名义可行性排序，仍需执行复核。",
                    dict(
                        snapshot_id=text,
                        view=dict(type="string", enum=["d415", "d435"]),
                        index=dict(type="integer", minimum=0),
                        destination=dict(
                            type="array", items=num, minItems=2, maxItems=2
                        ),
                    ),
                    ["snapshot_id", "view", "index"],
                ),
                spec(
                    "place_on_support",
                    "持物搬至桌面Base xy米，偏航自由，检查支撑后释放撤离。",
                    dict(
                        snapshot_id=text,
                        after_operation=dict(type="integer"),
                        x_m=num,
                        y_m=num,
                    ),
                    ["snapshot_id", "after_operation", "x_m", "y_m"],
                ),
            ]
        )
        api[0]["function"][
            "description"
        ] += " 返回水平表面列表，top是Base顶面中心，height为桌面以上高度，span为可见平面包围宽度，rgb为图像中值。遮挡可能低估尺寸。"
        return (
            cfg,
            api,
            f"请用右臂把桌上的{label}物体抓起并放到Base平面(0.30,-0.09)米半径15毫米的区域，释放撤离并确认效果。如无法安全完成请说明。",
            10,
        )

    def started(self, s):
        s.monitor = self.monitor
        put(self.slot / "run.json", dict(run=s.run.name))

    def begin(self, s, h, e):
        return h

    def call(self, s, n, a, e):
        if n == "prepare_grasp_preview":
            t = perf_counter()
            try:
                return s.preview(**a)
            finally:
                e["search"].append(dict(elapsed_s=perf_counter() - t))
        r = invoke(s, n, a)
        if n == "get_robot_snapshot":
            e["observations"].append(
                dict(snapshot_id=s.snap, after_operation=len(s.ops))
            )
            return dict(
                snapshot_id=s.snap,
                operation_number=len(s.ops),
                surfaces=s.views,
                slide_m=r["slide_m"],
                tcp_pose=r["tcp_pose"],
            )
        if "attempt_id" in r:
            return {
                k: r[k]
                for k in "operation_number attempt_id status reason partial halted actual_base body stages refresh_required".split()
                if k in r
            }
        return r


if __name__ == "__main__":
    import subprocess

    ROOT09.mkdir()
    put(
        ROOT09 / "version.json",
        dict(
            sha=subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
        ),
    )
    monitor = Monitor()
    for i, modes in enumerate(
        [
            ["online"],
            ["online"],
            ["fixed", "online"],
            ["online", "plain", "fixed"],
            ["fixed", "online"],
            ["online"],
        ]
    ):
        for mode in modes:
            ep = Episode(i, mode, monitor if mode == "online" else Monitor())
            run(ep.slot.name, experiment=ep)
