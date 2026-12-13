"""Offline paired diagnostic. No evaluation data passed to either predictor."""
from unified10 import HERE, MetricView, Image, np, json, K
from backend import read
import csv, sys


def rows():
    for d in sorted((HERE / "runs/detect10").iterdir()):
        x = read(d / "identity.json")
        f = HERE / "runs" / x["run"]
        snap = x["snapshot"]
        v = MetricView(
            np.array(Image.open(f / (snap + "d415.png"))),
            np.load(f / (snap + "d415.npy")),
            np.array(read(f / (snap + ".json"))["frames"]["d415"]["T_base_optical"]),
            K["d415"],
            snap,
            "d415",
            "mujoco",
            "openarm_body_link0",
        )
        for j, name in enumerate(["banana", "apple", "bottle", "scissors"]):
            r = read(d / (name + ".result.json"))
            p = np.fromfile(
                HERE / "runs/clip10" / (d.name + name + ".f32"), dtype="<f4"
            ).reshape(v.depth.shape)
            for mode in ["strict", "schema_replay", "clip"]:
                est = None
                try:
                    if mode == "clip":
                        est = v.locate(name, None, prediction=(p, {}))[0]
                    elif mode == "schema_replay" and r.get("error") == "format":
                        (a,) = json.loads(
                            r["response"]["choices"][0]["message"]["content"]
                        )
                        assert a["label"] == name
                        est = v.locate(name, a["bbox_2d"])[0]
                    else:
                        est = r.get("measurement")
                except (ValueError, TypeError, KeyError, AssertionError):
                    pass
                dist = None
                if est and j < 3:
                    q = np.load(f / "physics.npz")["qpos"][-1]
                    k = read(f / "layout.json")["block" + str(j)]
                    dist = float(
                        np.linalg.norm(
                            q[k : k + 2] - est["geometry"]["visible_centroid_m"][:2]
                        )
                    )
                yield dict(
                    layout=d.name,
                    query=name,
                    mode=mode,
                    error_m=dist,
                    found=bool(est),
                    max_response=float(p.max()) if mode == "clip" else None,
                    absent_correct=(not est and (mode == "clip" or r.get("box") == []))
                    if j == 3
                    else None,
                    model_s=r["model_s"] if mode == "strict" else None,
                )


w = csv.DictWriter(sys.stdout, fieldnames=list(next(rows())))
w.writeheader()
w.writerows(rows())
