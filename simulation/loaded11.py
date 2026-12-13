"""Deterministic integration test, not a model trial. One scene per process."""
import sys
from ompl import util
from local11 import LocalBody
from unified10 import Monitor, put
from timing04 import follow
from evaluate import evaluate


def trial(x, seed, margin):
    util.RNG.setSeed(seed)
    sim = LocalBody(
        dict(
            objects=[[0, -0.12, 0.2, "blue"]],
            shapes09=[["box", [0.05] * 3]],
            free_yaw08=True,
            hybrid11=True,
            window04=True,
            zone=[x, -0.12],
            barrier11=[(x - 0.33) / 2, -0.12, 0.006, 0.024, 0.089],
            margin11=margin,
            ompl_seed=seed,
        )
    )
    print(sim.run.name, flush=True)
    sim.monitor = Monitor()
    try:
        sim.get_robot_snapshot()
        i = next(
            i for i, r in enumerate(sim.views["d415"]) if r["rgb"][2] > r["rgb"][0]
        )
        p = sim.preview(sim.snap, "d415", i, None)["options"][0]
        r = sim.dispatch("execute_grasp_attempt", preview_id=p["preview_id"])
        if r["status"] == "completed":
            sim.get_robot_snapshot()
            r = sim.dispatch(
                "place_on_support",
                snapshot_id=sim.snap,
                x_m=x,
                y_m=-0.12,
                after_operation=1,
            )
        print(r["status"], r.get("reason"))
    finally:
        follow(sim)
        sim.close()
    print(evaluate(sim.run)["objects"][0])


if __name__ == "__main__":
    trial(float(sys.argv[1]), int(sys.argv[2]), float(sys.argv[3]))
