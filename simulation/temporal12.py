"""Read-only development replay. Inference uses only calibrated depth, never qpos."""
from curved11 import curve, axes, table, half
from vision import project, capture, K
from model import mj, make
from pathlib import Path
import cv2, json, time, numpy as np, sys


def detect(z, T, name):
    p = project(z, T, K[name])
    h = (p - table) @ axes[:, 2] - half[2]
    mask = (z > 0) & np.isfinite(z) & (h > 0.008) & (h < 0.14)
    n, l, stats, _ = cv2.connectedComponentsWithStats(mask.astype("uint8"))
    hits = []
    for i in range(1, n):
        x, y, w, t, k = stats[i]
        if k < 200 or min(x, y, l.shape[1] - x - w, l.shape[0] - y - t) < 2:
            continue
        r = curve(p[l == i])
        if r and r["fit"] == "radial":
            hits.append(r)
    return hits


def evidence(rows):
    # Only unique radial observations with consistent size and no sampling holes.
    if len(rows) < 2 or any(len(x["d415"]) != 1 for x in rows):
        return dict(status="insufficient")
    z = [x["d415"][0] for x in rows]
    if (
        np.ptp([x["span"][0] for x in z]) > 0.003
        or np.max(np.diff([x["t"] for x in rows])) > 0.111
    ):
        return dict(status="ambiguous")
    p = np.array([x.get("center", x.get("top")) for x in z])
    dist = float(np.linalg.norm(p - p[-1], axis=1).max())
    err = float(max(x["p95_m"] for x in z))
    return dict(
        status="change"
        if dist > 0.002 + err
        else "limited_change"
        if dist + err < 0.002
        else "borderline",
        extent_mm=1000 * dist,
        fit_p95_mm=1000 * err,
        duration=rows[-1]["t"] - rows[0]["t"],
        samples=len(rows),
    )


def replay(f, out, tracked=False):
    from track12 import Track

    tracker = Track()
    out.mkdir()
    read = lambda key: json.loads((f / (key + ".json")).read_text())
    m = make(read("config"))
    d = mj.MjData(m)
    trace = np.load(f / "physics.npz")
    t = trace["time"]
    phases = read("stages")
    start = phases[0]["initial_time"]
    end = next(
        (x["initial_time"] for x in phases if x["label"] == "alignment"),
        read("window")["T1"]["t"],
    )
    at = read("window")["T1"]["sample"] - 1
    ids = set(range(round(start * 100) - 1, round(end * 100), 10)) | {
        round(end * 100) - 1
    }
    for j in [at, len(t) - 1]:
        ids.update(range(j - 100, j + 1, 10))
    rows = {}
    with mj.Renderer(m, 480, 640) as renderer:
        for i in sorted(ids):
            d.qpos[:] = trace["qpos"][i]
            mj.mj_forward(m, d)
            row = dict(t=float(t[i]), index=i)
            data = {}
            for n in K:
                rgb, z, T = capture(m, d, renderer, n)
                data.update({n: z, n + "T": T})
                a = time.perf_counter()
                row[n] = tracker.observe(rgb, z, T, n) if tracked else detect(z, T, n)
                row[n + "_s"] = time.perf_counter() - a
            if not tracked:
                np.savez_compressed(out / f"{i}.npz", **data)
            rows[i] = row
    (out / "observations.json").write_text(json.dumps(list(rows.values())))
    report = {}
    for key, j in [("decision", at), ("follow", len(t) - 1)]:
        report[key] = evidence([rows[i] for i in range(j - 100, j + 1, 10)])
    a = rows[round(start * 100) - 1]["d415"]
    b = rows[round(end * 100) - 1]
    if len(a) == len(b["d415"]) == len(b["d435"]) == 1:
        x, y, z = [
            np.array(v[0].get("center", v[0].get("top")))
            for v in (a, b["d415"], b["d435"])
        ]
        report["association"] = dict(
            old_wrist_mm=float(np.linalg.norm(z - x) * 1000),
            fresh_pair_mm=float(np.linalg.norm(z - y) * 1000),
            base_shift_mm=float(np.linalg.norm(y - x) * 1000),
        )
    print(f.name, report, flush=True)
    (out / "report.json").write_text(json.dumps(report))


if __name__ == "__main__":
    for k in sys.argv[1:]:
        (f,) = Path("runs").glob(k + "*")
        replay(f, Path("runs") / ("time12_" + f.name))
        replay(f, Path("runs") / ("robust12_" + f.name), True)
