"""Offline oracle scoring for time-aligned vision. No exposure to model."""
from temporal12 import evidence, Path, np, json


def assess(folder):
    f = Path("runs") / folder.name.split("_")[1]
    load = lambda path: json.loads(path.read_text())
    w = load(f / "window.json")
    trace = np.load(f / "physics.npz")
    j = load(f / "layout.json")["block0"]
    xyz = trace["qpos"][:, j : j + 3]
    r = {v["index"]: v for v in load(folder / "observations.json")}
    start = min(r)
    pre = next(
        (
            s["initial_time"]
            for s in load(f / "stages.json")
            if s["label"] == "alignment"
        ),
        w["T1"]["t"],
    )
    end = round(pre * 100) - 1
    out = dict(
        source=f.name,
        approach_motion_mm=float(np.linalg.norm(xyz[end] - xyz[start]) * 1000),
    )

    def single(i, c):
        a = r[i][c]
        return np.array(a[0]["center"]) if len(a) == 1 else None

    a = single(start, "d415")
    b = single(end, "d435")
    if a is not None and b is not None:
        out["old_to_wrist_mm"] = float(np.linalg.norm(a - b) * 1000)
        both = [
            i
            for i in r
            if i <= end and all(single(i, n) is not None for n in ("d415", "d435"))
        ]
        if both:
            k = max(both)
            out.update(
                latest_pair_age_s=(end - k) * 0.01,
                pair_mm=float(
                    np.linalg.norm(single(k, "d415") - single(k, "d435")) * 1000
                ),
                fresh_to_wrist_mm=float(np.linalg.norm(single(k, "d415") - b) * 1000),
            )
    for key, stop in [("decision", w["T1"]["sample"] - 1), ("follow", len(xyz) - 1)]:
        ix = list(range(stop - 100, stop + 1, 10))
        out[key] = dict(
            true_extent_mm=float(
                1000
                * np.linalg.norm(xyz[stop - 99 : stop + 1] - xyz[stop], axis=1).max()
            )
        )
        for n in ("d415", "d435"):
            rows = [dict(t=r[i]["t"], d415=r[i][n]) for i in ix]
            out[key][n] = evidence(rows)
    return out


if __name__ == "__main__":
    for p in sorted(Path("runs").glob("robust12_*")):
        print(json.dumps(assess(p)))
