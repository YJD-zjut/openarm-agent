from backend import make, mj, np, fk
from state05 import gap
from probe05 import HERE, json, payload, ARMS
from formal05 import Transfer, ROOT, TASKS

m = make({})
d = mj.MjData(m)
for a, b in [(0.012, 0.012), (0.024, 0.025), (0.044, 0.044)]:
    d.qpos[16:18] = [a, b]
    mj.mj_forward(m, d)
    t = fk(d)
    inner = []
    for s in ("right", "left"):
        g = m.geom("openarm_right_" + s + "_finger_collision").id
        i = m.geom_dataid[g]
        j = m.mesh_vertadr[i]
        v = (
            m.mesh_vert[j : j + m.mesh_vertnum[i]] @ d.geom_xmat[g].reshape(3, 3).T
            + d.geom_xpos[g]
        )
        pts = (v - t[:3, 3]) @ t[:3, :3]
        inner.append(abs(pts[:, 1]).min())
    state = dict(
        joint_state=dict(name=[m.joint(i).name for i in [17, 16]], position=[b, a])
    )
    print("mesh, estimate", sum(inner), gap(state))
    assert abs(sum(inner) - gap(state)) < 1e-5
for args in TASKS:
    x = Transfer(*args)
    x.setup()
if __name__ == "__main__":
    root = HERE / "runs" / "desktop04"
    for i in range(10):
        path = root / f"judge{i}"
        f = HERE / "runs" / json.loads((path / "fixture.json").read_text())["run"]
        for arm in ARMS:
            p = payload(f, arm)
            if arm == "S0":
                assert p == json.loads((path / "B2" / "0.request.json").read_text())
            s = p["messages"][1]["content"]
            assert len(s) == (1 if arm == "Q" else 5 if arm in ("V", "M0", "M4") else 9)
            assert not any(
                k in s[0]["text"]
                for k in (
                    "qpos",
                    "classification",
                    "contacts",
                    "bilateral",
                    "fixture_height",
                    "T1",
                    "ctrl",
                    "truth04",
                )
            )
    print("10 S0 parity checks, 70 payload structure checks passed")
