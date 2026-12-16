from limits13 import bounds, check, preflight
from transfer10 import (
    Panda,
    CAMS,
    Scene,
    MetricView,
    HERE,
    uid,
    Image,
    put,
    subprocess,
    os,
    json,
    np,
    SimpleNamespace,
)
from skills11 import sections
from scipy.spatial.transform import Rotation as R


class Arm(Panda):
    def __init__(self, cfg):
        self.run = HERE / "runs" / uid()
        self.run.mkdir()
        put(self.run / "config.json", cfg)
        print(self.run, flush=True)
        base = HERE.parent.parent
        self.p = subprocess.Popen(
            [
                base / "v10/benchmark/bin/python",
                HERE / "panda11.py",
                self.run,
                HERE / "runs" / "cross14" / str(int(cfg["fixture14"])) / "states.npy"
                if "fixture14" in cfg
                else base / "v12" / (cfg["suite12"] + ".npy")
                if "suite12" in cfg
                else base / "v11/pruned_init.npy",
                str(cfg["initial"]),
                *getattr(self,"worker_flags",()),
            ],
            env=dict(
                os.environ, LIBERO_CONFIG_PATH=str(base / "v10/lcfg"), PYTHONPATH=""
            ),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            text=True,
        )
        self.d = SimpleNamespace(time=0.0)
        self.locked = False
        self.snap = None
        self.scene = Scene()
        self.i = self.ops = 0
        self.frame(None)
        self.items = {}
        self.plans = {}
        self.carry = None

    def observe(self):
        self.frame(None)
        self.snap = uid()
        self.items.clear()
        self.plans.clear()
        for name in CAMS:
            from PIL import ImageDraw

            im = Image.fromarray(self.data[name])
            draw = ImageDraw.Draw(im)
            for tick in range(100, 1000, 100):
                j = round(im.width * tick / 1000)
                for pt in [(j, 9), (15, j)]:
                    draw.text(
                        pt,
                        str(tick),
                        anchor="mm",
                        fill="white",
                        stroke_width=1,
                        stroke_fill="black",
                    )
            im.save(self.run / (self.snap + name + ".png"))
        return dict(snapshot_id=self.snap, **self.state())

    def state(self):
        return dict(
            super().state(),
            opening_m=self.gap(),
            steps=int(self.data["steps"]),
            quat_xyzw=self.data["quat"].tolist(),
        )

    def gap(self):
        return float(np.ptp(self.data["jaw"]))

    def measure(self, camera, query, box, snapshot_id):
        if not self.snap or snapshot_id != self.snap:
            raise ValueError("stale")
        c = camera
        k = self.data[c + "_K"]
        v = MetricView(
            self.data[c],
            self.data[c + "_z"],
            self.data[c + "_T"],
            dict(fx=k[0, 0], fy=k[1, 1], ppx=k[0, 2] + 0.5, ppy=k[1, 2] + 0.5),
            self.snap,
            c,
            "libero",
            "world",
        )
        row, mask = self.scene.measure(v, query, box, self.run)
        # Opt-in paired engineering study. Keep original behavior by default.
        valid = v.inliers(mask)[0] if getattr(self, "scene_inliers17", False) else mask & v.valid
        pts = v.xyz[valid]
        center, high, choices = sections(pts, 0.078)
        if getattr(self, "contact_section", False) and not choices and self.carry is None:
            low, _ = bounds(float(self.data["base_z"]), float(self.data["surface"]))
            depth = min(high - low, .025, .5 * (high - float(self.data["surface"])))
            if depth > .010:
                # Use the visible envelope down to the intended finger contact.
                # Reject offsets and spans without sufficient opening margin.
                _, _, extra = sections(pts, .078, band_depth=depth)
                upper = pts[pts[:, 2] > high - depth, :2]
                for item in extra:
                    if item["kind"] != "section":
                        continue
                    span = np.abs((upper - item["xy"]) @ item["axis"])
                    width = 2 * float(np.max(span))
                    if .008 < width < .078 - .005:
                        choices.append(dict(item, width=width, kind="contact_envelope"))
        self.items[row["id"]] = (center, high, choices)
        return dict(
            id=row["id"],
            center_xy_m=center.tolist(),
            high_m=high,
            pixels=row["region"]["pixels"],
            uncertainty="visible geometry only",
        )

    def go(self, x, q):
        check(x, float(self.data["base_z"]), float(self.data["surface"]))
        self.frame(dict(xyz=list(x), quat=list(q)))
        if self.data["error"]:
            raise ValueError(str(self.data["error"]))

    def grip(self, s):
        self.frame(dict(grip=s))
        if self.data["error"]:
            raise ValueError(str(self.data["error"]))

    def preview(self, object_id):
        center, high, items = self.items[object_id]
        options = []
        rejected = {}
        for o in sorted(
            items,
            key=lambda p: (
                abs(p["axis"][0]),
                np.linalg.norm(p["xy"] - self.data["eef"][:2]),
            ),
        ):
            a = o["axis"]
            yaw = (np.arctan2(-a[0], a[1]) + np.pi / 2) % np.pi - np.pi / 2
            q = R.from_euler("ZX", [yaw, np.pi]).as_quat()
            floor = float(self.data["surface"])
            low, upper = bounds(float(self.data["base_z"]), floor)
            contact = max(low, high - min(0.025, 0.5 * (high - floor)))
            if contact + 0.085 > upper or high - contact < 0.003:
                continue
            x = np.r_[o["xy"], contact]
            try:
                preflight(
                    self.data["eef"],
                    [x + [0, 0, 0.085], x],
                    float(self.data["base_z"]),
                    floor,
                )
            except ValueError as exc:
                rejected[str(exc)] = rejected.get(str(exc), 0) + 1
                continue
            key = uid()
            self.plans[key] = (x, q, center)
            options.append(
                dict(
                    preview_id=key,
                    contact_m=x.tolist(),
                    mode=o["kind"],
                    width_m=o["width"],
                    yaw_rad=yaw,
                )
            )
        return dict(
            after_operation=self.ops,
            options=options,
            excluded=rejected,
            rejection=None
            if options
            else (
                "waypoint_filter" if rejected else "insufficient_section_or_clearance"
            ),
            scope="visible geometry; runtime tracking required",
        )

    def grasp(self, preview_id):
        if self.carry is not None:
            raise ValueError("already_loaded")
        x, q, center = self.plans[preview_id]
        up = np.array([0, 0, 0.085])
        self.grip(-1)
        self.go(x + up, q)
        self.go(x, q)
        self.grip(1)
        self.go(x + up, q)
        if self.gap() > 0.003:
            self.carry = (x[:2] - center, q)
        else:
            raise ValueError("no_gap_after_lift")

    def placement(self, target_id):
        if self.carry is None:
            raise ValueError("no_load_estimate")
        center, high, _ = self.items[target_id]
        delta, q = self.carry
        x = np.r_[center + delta, high + 0.037]
        up = np.array([0, 0, 0.065])
        preflight(
            self.data["eef"],
            [x + up, x, x + up],
            float(self.data["base_z"]),
            float(self.data["surface"]),
        )
        return x, q, up

    def place(self, target_id):
        x, q, up = self.placement(target_id)
        self.go(x + up, q)
        if self.gap() < 0.003:
            raise ValueError("loss_suspected")
        self.go(x, q)
        self.grip(-1)
        self.carry = None
        self.go(x + up, q)
