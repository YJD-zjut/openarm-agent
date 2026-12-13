"""Independent physical execution of every bounded diagnostic path."""
from backend import Sim, np, put, HERE, read
from timing04 import follow
import sys

root = HERE / "runs" / "paths10"
root.mkdir()
for i, item in enumerate(read(HERE / "runs" / sys.argv[1] / "paths.json")):
    s = Sim(dict(objects=[], seed=103))
    result = dict(run=s.run.name, status="unavailable")
    try:
        path = list(map(np.array, item["path"]))
        if path:
            assert np.allclose(path[0], s.d.qpos[9:16]) and not s.planner.check(
                s.d, path
            )
            for q in path[1:]:
                s.move(q, 0.044, "waypoint")
            result.update(
                status="completed",
                max_joint_error=float(max(abs(s.d.qpos[9:16] - path[-1]))),
            )
    except ValueError as e:
        result.update(status="stopped", reason=str(e))
    finally:
        follow(s)
        s.close()
        put(root / f"{i}.json", result)
        print(result, flush=True)
