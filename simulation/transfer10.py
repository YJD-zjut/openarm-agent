from unified10 import (
    Scene,
    MetricView,
    Task,
    run,
    put,
    HERE,
    uid,
    Image,
    np,
    json,
    spec,
    subprocess,
)
from types import SimpleNamespace
import os

CAMS = ("agentview", "robot0_eye_in_hand")


class Panda:
    def __init__(self, cfg):
        self.run = HERE / "runs" / "panda10"
        self.run.mkdir()
        home = HERE.parent.parent / "v10"
        self.p = subprocess.Popen(
            [home / "benchmark/bin/python", HERE / "panda10.py", self.run],
            env=dict(os.environ, LIBERO_CONFIG_PATH=str(home / "lcfg"), PYTHONPATH=""),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            text=True,
        )
        self.d = SimpleNamespace(time=0.0)
        self.locked = False
        self.snap = None
        self.scene = Scene()
        self.i = 0
        self.ops = 0
        self.frame(None)

    def frame(self, u):
        print(json.dumps(u), file=self.p.stdin, flush=True)
        for line in self.p.stdout:
            if line.strip() == f"READY {self.i}":
                break
        else:
            raise RuntimeError("LIBERO worker exited")
        with np.load(self.run / f"{self.i}.npz") as f:
            self.data = dict(f)
        self.i += 1
        self.d.time = float(self.data["time"])

    def state(self):
        return dict(
            position_world_m=self.data["eef"].tolist(),
            sim_time=self.d.time,
            operation_number=self.ops,
        )

    def close(self):
        self.p.stdin.close()
        self.p.wait(timeout=30)

    def call(self, n, a):
        if n == "get_robot_state":
            return self.state()
        if n == "get_robot_snapshot":
            self.snap = uid()
            for name in CAMS:
                Image.fromarray(self.data[name]).save(
                    self.run / (self.snap + name + ".png")
                )
            return dict(snapshot_id=self.snap, **self.state())
        if not self.snap or a.pop("snapshot_id") != self.snap:
            raise ValueError("expired")
        if n == "locate_object":
            c = a["camera"]
            k = self.data[c + "_K"]
            view = MetricView(
                self.data[c],
                self.data[c + "_z"],
                self.data[c + "_T"],
                dict(fx=k[0, 0], fy=k[1, 1], ppx=k[0, 2] + 0.5, ppy=k[1, 2] + 0.5),
                self.snap,
                c,
                "libero",
                "world",
            )
            row, _ = self.scene.measure(view, a["query"], a["box"], self.run)
            return dict(
                id=row["id"],
                visible_centroid_m=row["geometry"]["visible_centroid_m"],
                pixels=row["region"]["pixels"],
            )
        if n != "probe_motion" or self.ops or a["after_operation"] != 0:
            raise ValueError("budget")
        self.snap = None
        before = self.state()
        self.frame(a["u"])
        self.ops += 1
        return dict(before=before, after=self.state(), command=a["u"])


class Trial:
    cameras = CAMS
    sim_class = Panda
    system = (
        "仅LIBERO Panda仿真。双相机顺序为agentview、robot0_eye_in_hand。world坐标米。没有抓取权限，最多一次小幅测试动作。"
    )

    def setup(self):
        st = dict(type="string")
        api = [
            spec("get_robot_snapshot", "同步图像和本体状态"),
            spec("get_robot_state", "当前末端位置"),
            spec(
                "locate_object",
                "按图像紧框测量可见点中心，box为0到1000的xmin ymin xmax ymax",
                dict(
                    snapshot_id=st,
                    camera=dict(type="string", enum=list(CAMS)),
                    query=st,
                    box=dict(
                        type="array",
                        items=dict(type="integer", minimum=0, maximum=1000),
                        minItems=4,
                        maxItems=4,
                    ),
                ),
                ["snapshot_id", "camera", "query", "box"],
            ),
            spec(
                "probe_motion",
                "四步归一化OSC平移测试，u为xyz控制量，不是米。",
                dict(
                    snapshot_id=st,
                    after_operation=dict(type="integer"),
                    u=dict(
                        type="array",
                        items=dict(type="number", minimum=-0.15, maximum=0.15),
                        minItems=3,
                        maxItems=3,
                    ),
                ),
                ["snapshot_id", "after_operation", "u"],
            ),
        ]
        return {}, api, "请在全局图像定位一个黑碗，测量可见几何。测试末端小幅上移并汇报实际变化。", 7

    def begin(self, s, h, e):
        return h

    def call(self, s, n, a, e):
        return s.call(n, a.copy())


if __name__ == "__main__":
    run("panda", experiment=Trial())
