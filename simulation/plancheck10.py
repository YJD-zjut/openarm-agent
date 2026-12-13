from backend import Sim, np, put, HERE
from motion10 import connect
from ompl import util

util.RNG.setSeed(901)
s = Sim(dict(objects=[], seed=103))
print(s.run, flush=True)
try:
    rng = np.random.default_rng(121)
    a = s.d.qpos[9:16].copy()
    log = []
    for i in range(400):
        q = rng.uniform(*s.m.jnt_range[9:16].T)
        if s.planner.check(s.d, [q, q]):
            continue
        hit = s.planner.check(s.d, [a, q])
        if not hit and log:
            continue
        r = connect(s.planner, s.d, a, q, 2)
        r.update(draw=i, direct_contacts=hit[:3], target=q.tolist())
        log.append(r)
        print(i, r["status"], r["seconds"], len(r["path"]), flush=True)
        put(s.run / "paths.json", log)
        if len(log) >= 4:
            break
finally:
    s.close()
