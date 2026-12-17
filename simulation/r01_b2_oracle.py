"""Separate static diagnosis only; never imported into scene or controller."""
from r01_b2 import *

root = Path("../../R01")
p, _, states = archived(root, "K1")
s = Static(p / "actual.xml")
s.reset(states[9, 1 : 1 + s.m.nq])
row = json.loads((root / "b1/shadow.json").read_text())["K1-10-32"]
q = paths_of(row)["direct0"][-1]
print("contacts", s.hits(q))
m, d = s.m, s.d
for i in hand(m):
    print(
        i,
        min(
            (mj.mj_geomDistance(m, d, i, j, 0.2, None) * 1000, j)
            for j in np.where(m.geom_bodyid == 19)[0]
            if m.geom_contype[j] or m.geom_conaffinity[j]
        ),
    )
pts = cloud(np.load(p / "1.npz"))["agentview"]
for i, (n, b) in hand(m).items():
    local = (pts - d.geom_xpos[i]) @ d.geom_xmat[i].reshape(3, 3)
    local = local[np.linalg.norm(local, axis=1) <= m.geom_rbound[i]]
    if len(local):
        gap = (local @ n.T + b).max(axis=1)
        print("visible hull", i, int((gap <= 0).sum()), 1000 * gap.min())
for i in (66, 68, 79):
    print(
        "geom",
        i,
        m.geom_type[i],
        m.geom_contype[i],
        m.geom_conaffinity[i],
        m.geom_group[i],
        d.geom_xpos[i],
        m.geom_size[i],
    )
for cutoff in (0.001, 0.01, 0.05, 0.2):
    line = np.zeros(6)
    print("cutoff", cutoff, mj.mj_geomDistance(m, d, 66, 79, cutoff, line), line)
from scipy.spatial import ConvexHull


def verts(i):
    rot = d.geom_xmat[i].reshape(3, 3)
    if m.geom_type[i] == 6:
        import itertools

        x = np.array(list(itertools.product([-1, 1], repeat=3))) * m.geom_size[i]
    else:
        assert m.geom_type[i] == 7
        j = m.geom_dataid[i]
        a = m.mesh_vertadr[j]
        x = m.mesh_vert[a : a + m.mesh_vertnum[j]]
    return x @ rot.T + d.geom_xpos[i]


# A positive separating projection on ANY axis certifies separation.
for i in hand(m):
    x = verts(i)
    margins = []
    for j in np.where(m.geom_bodyid == 19)[0]:
        if not (m.geom_contype[j] or m.geom_conaffinity[j]):
            continue
        y = verts(j)
        axes = np.vstack([ConvexHull(t).equations[:, :3] for t in (x, y)])
        l = x @ axes.T
        r = y @ axes.T
        margins.append(
            (
                max((l.min(0) - r.max(0)).max(), (r.min(0) - l.max(0)).max()) * 1000,
                int(j),
            )
        )
    print("face axis minimum lower bound mm", i, min(margins))
