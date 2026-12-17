"""B2 offline diagnostic. No actuation. Candidate paths are frozen, not online."""
from pathlib import Path
import json
import numpy as np
import mujoco as mj
from scipy.spatial import cKDTree
from scipy.spatial.transform import Rotation as R
from r01_shadow import Static, archived, samples, cloud
from r01_shadow_check import hand
from scipy.ndimage import maximum_filter


def rays(s, packet, c, shift):
    m, d = s.m, s.d
    # Enable only robot visual meshes. No environment depth or segmentation queries.
    keep = np.array([b in s.robot for b in m.geom_bodyid]) & (m.geom_group == 1)
    old = m.geom_group.copy()
    k, T, z = [packet[c + i] for i in ("_K", "_T", "_z")]
    y, x = np.indices(z.shape)
    v = (
        np.stack(
            (
                (x + shift - k[0, 2]) / k[0, 0],
                (y + shift - k[1, 2]) / k[1, 1],
                np.ones_like(x),
            ),
            axis=-1,
        )
        @ T[:3, :3].T
    )
    ids = np.empty(1, np.int32)
    mask = np.array([0, 1, 0, 0, 0, 0], np.uint8)
    origin = T[:3, 3].copy()
    try:
        m.geom_group[:] = keep

        def depth(direction):
            t = mj.mj_ray(m, d, origin, direction, mask, 1, -1, ids)
            if t >= 0:
                assert keep[ids[0]]
            return t

        return np.array([depth(u) for u in v.reshape(-1, 3)]).reshape(z.shape)
    finally:
        m.geom_group[:] = old


def kinds(z, robot, eps):
    valid = np.isfinite(z) & (z > 0)
    own = robot > 0
    return np.select(
        [~valid, own & (abs(z - robot) <= eps), own & (z > robot + eps)],
        ["unknown", "self", "unknown"],
        default="occupied",
    )


def query(xyz, k, T, z, labels, eps):
    p = (xyz - T[:3, 3]) @ T[:3, :3]
    uv = np.rint(
        (p[:, :2] / np.maximum(p[:, 2:], 1e-10)) * [k[0, 0], k[1, 1]] + k[:2, 2]
    )
    ok = (p[:, 2] > 0) & (uv >= 0).all(1) & (uv < z.shape[::-1]).all(1)
    out = np.full(len(p), "unknown", dtype="<U8")
    i, j = uv[ok].astype(int).T
    diff = p[ok, 2] - z[j, i]
    tag = labels[j, i]
    out[ok] = np.select(
        [tag == "unknown", diff < -eps, abs(diff) <= eps],
        ["unknown", "free", tag],
        default="unknown",
    )
    return out


def counts(x):
    return {k: int((x == k).sum()) for k in ("self", "occupied", "free", "unknown")}


def scene(s, packet, paths, shift):
    shapes = hand(s.m)
    cameras = {}
    details = {}
    bands = {}
    for cam, pts in cloud(packet).items():
        k, T, z = [packet[cam + i] for i in ("_K", "_T", "_z")]
        valid = np.isfinite(z) & (z > 0)
        robot = rays(s, packet, cam, shift)
        if shift:
            T2 = T[:3, :3]
            pts = (
                pts + (T2[:, 0] / k[0, 0] + T2[:, 1] / k[1, 1]) * shift * z[valid, None]
            )
            k = k.copy()
            k[:2, 2] -= shift
        labels = kinds(z, robot, 0.003)
        # One-pixel silhouette uncertainty, not a deletion of foreground evidence.
        edge = maximum_filter(robot > 0, size=3) & (robot <= 0)
        tags = labels.copy()
        tags[edge] = "unknown"
        # Local depth envelope: inconsistent near-silhouette evidence stays unknown.
        lo = -maximum_filter(np.where(robot > 0, -robot, -np.inf), size=3)
        band = tags.copy()
        band[(tags == "occupied") & (z >= lo - 0.003)] = "unknown"
        bands[cam] = band[valid]
        details[cam] = dict(pixels=counts(labels), predicted=int((robot > 0).sum()))
        cameras[cam] = (cKDTree(pts), k, T, z, tags, valid, robot)
    print(details, flush=True)
    report = {}
    for cam, (_, k, T, z, labels, valid, robot) in list(cameras.items()):
        cameras[cam] = (cameras[cam][0], k, T, z, labels, valid, robot[valid])
    for name, path in paths.items():
        rows = []
        for i, q in enumerate(samples(path, 0.012)):
            s.d.qpos[:7] = q
            mj.mj_kinematics(s.m, s.d)
            centers = []
            tally = {}
            for g, (n, b) in shapes.items():
                body = s.m.geom_bodyid[g]
                rot = s.d.xmat[body].reshape(3, 3)
                center = s.d.xpos[body] + rot @ s.m.geom_pos[g]
                centers.append(center)
                ori = rot @ R.from_quat(np.roll(s.m.geom_quat[g], -1)).as_matrix()
                for cam, (tree, k, T, z, labels, valid, robot) in cameras.items():
                    ids = tree.query_ball_point(center, s.m.geom_rbound[g])
                    if not ids:
                        continue
                    pts = (tree.data[ids] - center) @ ori
                    inside = np.all(pts @ n.T + b <= 0, axis=1)
                    if inside.any():
                        ix = np.asarray(ids)[inside]
                        bucket = tally.setdefault(cam, [])
                        bucket.extend(ix)
            tags = {}
            for cam, (tree, k, T, z, labels, valid, robot) in cameras.items():
                ix = np.unique(tally.get(cam, [])).astype(int)
                tags[cam] = dict(
                    raw=len(ix),
                    centers=counts(query(np.array(centers), k, T, z, labels, 0.003)),
                )
                tags[cam]["edge_control"] = counts(
                    labels.flat[np.flatnonzero(valid)[ix]]
                )
                tags[cam]["envelope"] = counts(bands[cam][ix])
                for mm in [1, 3, 6]:
                    tags[cam][str(mm)] = counts(
                        kinds(z[valid][ix], robot[ix], mm * 0.001)
                    )
            rows.append(tags)
        report[name] = rows
        print(
            name,
            len(rows),
            [
                sum(
                    any(
                        t["raw"] if mm == "raw" else t[mm]["occupied"]
                        for t in r.values()
                    )
                    for r in rows
                )
                for mm in ["raw", "1", "3", "6", "envelope"]
            ],
            flush=True,
        )
    return dict(cameras=details, paths=report)


def paths_of(r):
    paths = {
        "direct" + str(i): v["direct"]["nodes"]
        for i, v in enumerate(r["ik"])
        if "direct" in v
    }
    paths.update({k: v["nodes"] for k, v in r["via"].items() if "nodes" in v})
    paths["rrt"] = r["rrt"]["nodes"]
    return {k: np.array(v) for k, v in paths.items()}


if __name__ == "__main__":
    root = Path("../../R01")
    r = json.loads((root / "b1/shadow.json").read_text())["K1-10-32"]
    p, _, states = archived(root, "K1")
    s = Static(p / "actual.xml")
    start = states[9, 1:10]
    # Only the robot joint state from the archive.
    q = s.m.qpos0.copy()
    q[:9] = start
    s.reset(q)
    packet = np.load(p / "1.npz")
    assert (
        packet["steps"] == 10
        and np.linalg.norm(s.fk(start[:7])[0] - packet["eef"]) < 1e-4
    )
    paths = paths_of(r)
    import sys

    result = scene(s, packet, paths, float(sys.argv[1]))
    (root / ("b2/half.json" if float(sys.argv[1]) else "b2/base.json")).write_text(
        json.dumps(result, separators=(",", ":")) + "\n"
    )
