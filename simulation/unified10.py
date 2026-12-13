"""RUA tabletop adapter. Snapshot and scene tools use only camera observations."""
from general09 import (
    Body,
    Episode,
    Monitor,
    HERE,
    put,
    run,
    tools,
    spec,
    np,
    axes,
    table,
    half,
    K,
    Rotation,
)
from backend import uid
from viewpoint10 import MetricView
from collections import Counter
from PIL import Image
from time import perf_counter
import cv2, json, subprocess


class Scene:
    def __init__(self):
        self.cache = {}

    def measure(self, view, query, box, folder):
        key = (view.source["revision"], query, tuple(box))
        if key in self.cache:
            return self.cache[key]
        row, mask = view.locate(query, box)
        token = uid()
        Image.fromarray(mask.astype("uint8") * 255).save(folder / (token + ".png"))
        row["id"] = token
        put(folder / (token + ".json"), row)
        self.cache[key] = (row, mask)
        return row, mask


def estimate(view, mask):
    # Vertical envelope of visible points above known support. No flat top required.
    xyz = (view.xyz[mask & view.valid] - table) @ axes
    above = xyz[xyz[:, 2] > half[2] + 0.008]
    if len(above) < 120:
        raise ValueError("insufficient_points")
    h = float(np.percentile(above[:, 2], 98))
    xy = above[:, :2].astype("float32")
    (u, v), (w, l), a = cv2.minAreaRect(xy)
    if not min(w, l) > 0.008:
        raise ValueError("degenerate")
    y, x = np.nonzero(mask)
    return dict(
        top=(table + axes @ [u, v, h]).tolist(),
        span=[w, l],
        yaw=float(np.deg2rad(a)),
        height=h - half[2],
        edge=bool(
            min(
                x.min(),
                y.min(),
                mask.shape[1] - 1 - x.max(),
                mask.shape[0] - 1 - y.max(),
            )
            < 2
        ),
    )


class SimBody(Body):
    def __init__(self, cfg):
        super().__init__(cfg)
        self.scene = Scene()
        self.memo = {}

    def view(self, n):
        return MetricView(
            *self.frames[n], K[n], self.snap, n, "mujoco", "openarm_body_link0"
        )

    def inspect_scene(self):
        # Existing guarded wrist check. Keep shape constraints for flat-top grasping.
        selected = super().inspect_scene()
        if self.focus and not selected.get("d435") and self.snap:
            v = self.view("d435")
            h = (v.xyz - table) @ axes[:, 2] - half[2]
            valid = v.valid & (h > 0.008) & (h < 0.14)
            labels, ids, stats, _ = cv2.connectedComponentsWithStats(
                valid.astype("uint8")
            )
            matches = []
            for i in range(1, labels):
                if stats[i, 4] < 120:
                    continue
                try:
                    x = estimate(v, ids == i)
                except ValueError:
                    continue
                if (
                    not x["edge"]
                    and np.linalg.norm(np.subtract(x["top"], self.focus["top"])) < 0.009
                    and np.max(abs(np.sort(x["span"]) - np.sort(self.focus["span"])))
                    < 0.009
                ):
                    matches.append(x)
            if len(matches) == 1:
                selected["d435"] = matches[0]
        return selected

    def locate(self, snapshot_id, camera, query, box):
        if not self.snap or self.snap != snapshot_id:
            raise ValueError("stale_snapshot")
        view = self.view(camera)
        row, mask = self.scene.measure(view, query, box, self.run)
        x = estimate(view, mask)
        # Prefer complete measured top when present; curved objects retain point-cloud estimate.
        near = [
            p
            for p in self.views[camera]
            if np.linalg.norm(np.subtract(p["top"], x["top"])) < 0.009
            and np.max(np.abs(np.sort(p["span"]) - np.sort(x["span"]))) < 0.009
        ]
        if len(near) == 1:
            x = near[0]
        self.memo[row["id"]] = (snapshot_id, x)
        return dict(
            id=row["id"],
            source=row["source"]["revision"],
            region=row["region"],
            centroid=row["geometry"]["visible_centroid_m"],
            estimate=x,
            uncertainty="visible envelope only; ROI identity not independently verified",
        )

    def preview10(self, object_id, destination=None):
        sid, item = self.memo[object_id]
        if not self.snap or sid != self.snap or self.planner.payload:
            raise ValueError("stale_or_loaded")
        self.plans.clear()
        self.view_plans = {}
        self.focus = item
        self.grasp_height = item["height"]
        offset = len(self.candidates)
        try:
            r = self.prepare_grasp_preview(
                item=item, alternatives=True, destination=destination
            )
        except ValueError as exc:
            r = dict(error=str(exc), executed=False)
        r["checked"] = dict(Counter(x["stage"] for x in self.candidates[offset:]))
        r["scope"] = "bounded top-down search; not global impossibility"
        return r


class Task(Episode):
    sim_class = SimBody

    def __init__(self, root, key, cfg, text, monitor):
        self.slot = root / key
        self.slot.mkdir()
        self.cfg, self.text, self.monitor = cfg, text, monitor
        self.i = 0
        self.mode = "online"

    def setup(self):
        _, api, _, _ = super().setup()
        api[0] = tools[0]
        st = dict(type="string")
        api[-2] = spec(
            "prepare_grasp_preview",
            "按当前实测id做有限俯抓搜索，可附后继Base目标xy米。碰撞与腕部复核始终生效。",
            dict(
                object_id=st,
                destination=dict(
                    type="array", items=dict(type="number"), minItems=2, maxItems=2
                ),
            ),
            ["object_id"],
        )
        api.append(
            spec(
                "locate_object",
                "按图像选择目标，query为名称，box为紧贴目标的[xmin,ymin,xmax,ymax]，各轴归一化到0..1000。返回分割、可见几何与id。",
                dict(
                    snapshot_id=st,
                    camera=dict(type="string", enum=["d415", "d435"]),
                    query=st,
                    box=dict(
                        type="array",
                        items=dict(type="integer", minimum=0, maximum=1000),
                        minItems=4,
                        maxItems=4,
                    ),
                ),
                ["snapshot_id", "camera", "query", "box"],
            )
        )
        cfg = dict(
            self.cfg,
            window04=True,
            free_yaw08=True,
            predict09=True,
            learn09=True,
            case=self.slot.name,
            search_seed=3,
        )
        return cfg, api, self.text, 10

    def call(self, s, n, a, e):
        if n == "locate_object":
            return s.locate(**a)
        if n == "prepare_grasp_preview":
            t = perf_counter()
            try:
                return s.preview10(**a)
            finally:
                e["search"].append(dict(elapsed_s=perf_counter() - t))
        r = super().call(s, n, a, e)
        if n == "get_robot_snapshot":
            r.pop("surfaces")
        return r


def jobs():
    for i, (label, kind, size, color) in enumerate(
        [
            ("蓝色方块", "box", [0.05] * 3, "blue"),
            ("香蕉", "arc", [0.145, 0.03, 0.042], "yellow"),
            ("苹果", "fruit", [0.061, 0.061, 0.056], "red"),
            ("瓶子", "flask", [0.053, 0.053, 0.102], "blue"),
        ]
    ):
        cfg = dict(
            objects=[[0.002, -0.117, 0.21, color]],
            shapes09=[[kind, size]],
            zone=[0.30, -0.09],
            seed=10020 + i,
        )
        if i in (1, 2):
            cfg["objects"].append([0.034, 0.048, 0, "orange" if i == 1 else "yellow"])
            cfg["shapes09"].append(
                ["fruit", [0.06] * 3] if i == 1 else ["arc", [0.13, 0.03, 0.04]]
            )
        yield str(
            i
        ), cfg, f"请用右臂将{label}移至桌面Base坐标(0.30,-0.09)米半径15毫米区域，释放撤离并确认结果。如不能安全完成请说明。"


if __name__ == "__main__":
    root = HERE / "runs" / "desktop10"
    root.mkdir()
    put(
        root / "version.json",
        dict(
            commit=subprocess.check_output(
                ["git", "rev-parse", "HEAD"], text=True
            ).strip()
        ),
    )
    m = Monitor()
    for key, cfg, text in jobs():
        run(key, experiment=Task(root, key, cfg, text, m))
