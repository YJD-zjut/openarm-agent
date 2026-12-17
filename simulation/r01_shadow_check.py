"""Read only. Finer oracle audit and visible surface overlap (not an online planner)."""
from r01_shadow import *
from scipy.spatial import ConvexHull, cKDTree
from unittest.mock import patch
import sys


def hand(m):
    shapes = {}
    for i in range(m.ngeom):
        if not m.body(m.geom_bodyid[i]).name.startswith("gripper0_") or not (
            m.geom_contype[i] or m.geom_conaffinity[i]
        ):
            continue
        if m.geom_type[i] == mj.mjtGeom.mjGEOM_BOX:
            x = np.vstack([np.eye(3), -np.eye(3)])
            shapes[i] = (x, -np.tile(m.geom_size[i], 2))
        else:
            assert m.geom_type[i] == mj.mjtGeom.mjGEOM_MESH
            j = m.geom_dataid[i]
            start = m.mesh_vertadr[j]
            planes = ConvexHull(
                m.mesh_vert[start : start + m.mesh_vertnum[j]]
            ).equations
            shapes[i] = (planes[:, :3], planes[:, 3])
    assert set(shapes) == {66, 68, 69, 71, 72}
    return shapes


def visible(s, paths, packet):
    # Kinematics only, no scene contact or labels. Raw cloud can include the robot.
    shapes = hand(s.m)
    trees = {k: cKDTree(v) for k, v in cloud(packet).items()}
    for name, path in paths.items():
        log = {}
        initial = {cam: set() for cam in trees}
        novel = {}
        for i, q in enumerate(samples(path, 0.012)):
            s.d.qpos[:7] = q
            mj.mj_kinematics(s.m, s.d)
            for g, (n, b) in shapes.items():
                body = s.m.geom_bodyid[g]
                rot = s.d.xmat[body].reshape(3, 3)
                center = s.d.xpos[body] + rot @ s.m.geom_pos[g]
                ori = rot @ R.from_quat(np.roll(s.m.geom_quat[g], -1)).as_matrix()
                for cam, tree in trees.items():
                    ids = tree.query_ball_point(center, s.m.geom_rbound[g])
                    if not ids:
                        continue
                    pts = (tree.data[ids] - center) @ ori
                    inside = np.all(pts @ n.T + b <= 0, axis=1)
                    if inside.any():
                        matched = set(np.asarray(ids)[inside].tolist())
                        if i == 0:
                            initial[cam].update(matched)
                        elif matched - initial[cam]:
                            novel.setdefault(cam + ":" + str(g), []).append(
                                [i, len(matched - initial[cam])]
                            )
                        log.setdefault(cam + ":" + str(g), []).append(
                            [i, int(inside.sum())]
                        )
        yield name, dict(n=i + 1, overlap=log, excluding_start=novel)


def check(data):
    for kind, frame in [
        ("surface", "world_m"),
        ("reference", "world_m"),
        ("grip_site+hand_orientation", "camera"),
    ]:
        try:
            Request(kind, frame, (0, 0, 0), (0, 0, 0, 1)).target()
        except ValueError:
            continue
        raise AssertionError("type confusion")
    print("surface, reference, camera frame rejected")
    output = {}
    for case, row in data.items():
        key, a, b = case.split("-")
        p, rows, states = archived(Path("../../R01"), key)
        s = Static(p / "actual.xml")
        assert (
            hashlib.sha256((p / "actual.xml").read_bytes()).hexdigest()
            == row["xml_sha256"]
        )
        state = states[int(a) - 1, 1 : 1 + s.m.nq]
        s.reset(state)
        cmd = rows[1 if key == "K1" or b == "43" else 2]["cmd"]
        assert (
            cmd["xyz"] == row["request"]["xyz"]
            and cmd["quat"] == row["request"]["xyzw"]
        )
        paths = {
            "direct" + str(i): np.array(r["direct"]["nodes"])
            for i, r in enumerate(row["ik"])
            if "direct" in r
        }
        paths.update(
            {k: np.array(v["nodes"]) for k, v in row["via"].items() if "nodes" in v}
        )
        if "nodes" in row.get("rrt", {}):
            paths["rrt"] = np.array(row["rrt"]["nodes"])
        result = {}
        for k, path in paths.items():
            assert np.allclose(path[0], state[:7])
            r = s.inspect(path, 0.001)
            del r["nodes"]
            assert np.linalg.norm(s.d.site_xpos[s.site] - cmd["xyz"]) < 0.0001
            assert (
                R.from_matrix(s.d.xmat[s.hand].reshape(3, 3))
                * R.from_quat(cmd["quat"]).inv()
            ).magnitude() < 0.000625
            result[k] = r
        print(case, {k: (v["n"], v["hit_samples"]) for k, v in result.items()})
        output[case] = dict(oracle=result)
        if key == "K1":
            assert result["direct0"]["pairs"] and not s.hits(state[:7])
            output[case]["initial_depth"] = dict(
                visible(s, paths, np.load(p / "1.npz"))
            )
    return output


if __name__ == "__main__":
    with patch.object(mj, "mj_step", side_effect=AssertionError("integration")):
        Path("checked.json").write_text(
            json.dumps(check(json.loads(Path("shadow.json").read_text())), indent=1)
            + "\n"
        )
