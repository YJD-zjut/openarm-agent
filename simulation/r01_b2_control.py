"""Compare path information, never dispatch. Controller outputs are offline only."""
from r01_b2 import *
from servo13 import Servo
from scipy.spatial.transform import Slerp
from unittest.mock import patch


def command(x, r, goal):
    dx = goal[0] - x
    dr = (goal[1] * r.inv()).as_rotvec()
    return np.r_[Servo({}).propose(dx)[1], np.clip(dr * 3.5, -0.35, 0.35), -1.0]


def profiles(s, path):
    # Joint interpolation versus linear TCP + SLERP at matched progress.
    def compare(a, b):
        x, r = s.fk(a)
        y, t = s.fk(b)
        u = np.linspace(0, 1, 21)
        fk = [s.fk(a + v * (b - a)) for v in u]
        rot = Slerp([0, 1], R.from_matrix([r.as_matrix(), t.as_matrix()]))(u)
        p = np.linalg.norm(
            np.array([f[0] for f in fk]) - x - u[:, None] * (y - x), axis=1
        )
        e = (R.from_matrix([f[1].as_matrix() for f in fk]) * rot.inv()).magnitude()
        return [1000 * max(p), max(e)]

    def dense(a, b):
        gap = compare(a, b)
        # Diagnostic subdivision only; not a permission threshold.
        if gap[0] <= 1 and gap[1] <= 0.01:
            return [(b, gap)]
        mid = 0.5 * (a + b)
        return dense(a, mid) + dense(mid, b)

    pairs = list(zip(path, path[1:]))
    packets = [v for a, b in pairs for v in dense(a, b)]
    assert np.array_equal(packets[-1][0], path[-1])
    return dict(
        joint_nodes=len(path),
        tcp_chord_mm_rad=np.max([compare(a, b) for a, b in pairs], 0).tolist(),
        subdivided_mm_rad=np.max([v for _, v in packets], 0).tolist(),
        subsegments=len(packets),
        joint_references=[q.tolist() for q, _ in packets],
    )


def main():
    assert kinds(np.array([np.nan, 1.0, 0.7, 1.3]), np.ones(4), 0.003).tolist() == [
        "unknown",
        "self",
        "occupied",
        "unknown",
    ]
    assert query(
        np.array([[0.0, 0.0, 0.8], [0.0, 0.0, 1.0], [0.0, 0.0, 1.2], [2.0, 0.0, 1.0]]),
        np.eye(3),
        np.eye(4),
        np.ones((1, 1)),
        np.array([["occupied"]]),
        0.003,
    ).tolist() == ["free", "occupied", "unknown", "unknown"]
    root = Path("../../R01")
    r = json.loads((root / "b1/shadow.json").read_text())["K1-10-32"]
    paths = paths_of(r)
    p, rows, states = archived(root, "K1")
    s = Static(p / "actual.xml")
    q = s.m.qpos0.copy()
    q[:9] = states[9, 1:10]
    s.reset(q)
    packet = np.load(p / "2.npz")
    cmd = rows[1]["cmd"]
    goal = np.array(cmd["xyz"]), R.from_quat(cmd["quat"])
    inputs = np.array(
        [
            json.loads(l)["u"]
            for l in (p / "evaluation/trace.jsonl").read_text().splitlines()[10:32]
        ]
    )
    replay = np.array(
        [command(h[:3], R.from_quat(h[3:]), goal) for h in packet["history"]]
    )
    err = np.max(abs(inputs - replay))
    print("historical K1 inputs", inputs.shape, "max abs", err)
    assert inputs.shape == (22, 7) and err < 1e-7
    out = dict(reconstruction_error=err, paths={})
    for key, path in paths.items():
        row = profiles(s, path)
        assert np.array_equal(path[0], q[:7])
        end = s.fk(path[-1])
        assert np.linalg.norm(end[0] - goal[0]) < 0.0001
        row["terminal_q"] = path[-1].tolist()
        row["first_osc_if_endpoint_only"] = command(*s.fk(q[:7]), goal).tolist()
        row["first_osc_nodes"] = command(*s.fk(q[:7]), s.fk(path[1])).tolist()
        out["paths"][key] = row
        print(
            key,
            row["joint_nodes"],
            np.round(row["tcp_chord_mm_rad"], 4),
            row["subsegments"],
        )
    out["redundancy_rad"] = np.linalg.norm(paths["direct0"][-1] - paths["direct2"][-1])
    assert out["redundancy_rad"] > 0.1
    print("same terminal intent, distinct q", out["redundancy_rad"])
    (root / "b2/control.json").write_text(json.dumps(out, indent=1) + "\n")


if __name__ == "__main__":
    with patch.object(mj, "mj_step", side_effect=AssertionError):
        main()
