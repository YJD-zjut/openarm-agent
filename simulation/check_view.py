"""Check that the spectator backdrop leaves the simulated dynamics unchanged."""
from model import make, mj, np

def check():
    bare, stage = make({}), make({}, backdrop=True)
    assert bare.geom("front_table").name == "front_table"
    assert stage.ngeom == bare.ngeom + 1
    floor = stage.geom("display_floor")
    assert not floor.contype[0] and not floor.conaffinity[0]
    states = []
    for m in [bare, stage]:
        d = mj.MjData(m)
        d.qpos[:18] = [0, 0, 0, 1.57, 0, 0, 0, .044, .044] * 2
        d.ctrl[:] = d.qpos[np.r_[0:8, 9:17]]
        for _ in range(500):
            mj.mj_step(m, d)
        states.append(np.r_[d.qpos, d.qvel])
    np.testing.assert_array_equal(*states)
    print("Viewer ground excluded from contacts; identical positions and velocities after 500 steps.")

if __name__ == "__main__":
    check()
