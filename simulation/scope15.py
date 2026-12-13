"""OpenArm simulation only. No object identity used by grasp planner."""
import json, sys, time
from general09 import Body, Monitor, np, HERE
from state05 import gap


def trial(seed, width, color, narrow=False, swap=False, predict=True):
    rng = np.random.default_rng(seed)
    obj = [*rng.uniform([-0.009, -0.13, -0.18], [0.009, -0.11, 0.18]), color]
    if narrow:
        obj = [*rng.uniform([-0.009, -0.131, -0.04], [-0.004, -0.126, 0.04]), color]
    start = time.perf_counter()
    s = Body(
        dict(
            objects=[obj],
            shapes09=[
                [
                    "box",
                    (
                        [0.084, width * 0.001, 0.052]
                        if swap
                        else [width * 0.001, 0.084, 0.052]
                    ),
                ]
            ],
            free_yaw08=True,
            window04=True,
            seed=seed,
            search_seed=3,
            predict09=predict,
        )
    )
    s.monitor = Monitor()
    row = dict(run=s.run.name, seed=seed, width=width, color=color)
    try:
        s.get_robot_snapshot()
        if len(s.views["d415"]) != 1:
            raise ValueError("ambiguous")
        row.update(view=s.views["d415"][0])
        opts = s.preview(s.snap, "d415", 0)["options"]
        if not opts:
            raise ValueError("no_preview")
        r = s.dispatch("execute_grasp_attempt", preview_id=opts[0]["preview_id"])
        row.update(status=r["status"])
    except ValueError as e:
        row.update(status=str(e))
    finally:
        st = s.get_robot_state()
        row.update(gap=gap(st) * 1000, t=st["sim_time"])
        s.close()
    row["wall"] = time.perf_counter() - start
    return row


if __name__ == "__main__":
    phase = sys.argv[1]
    if phase == "factor":
        with (HERE / "runs/scope15factor.jsonl").open("x") as f:
            for swap in [True, False]:
                for w in [44, 60]:
                    for c in ["blue", "red"]:
                        print(
                            json.dumps(trial(1500, w, c, swap=swap, predict=swap)),
                            file=f,
                            flush=True,
                        )
        sys.exit()
    with (HERE / "runs" / ("scope15" + phase + ".jsonl")).open("x") as out:
        for seed in {
            "dev2": [1500],
            "test": range(1511, 1519),
            "local": range(1521, 1529),
        }[phase]:
            for w in [44, 60]:
                for c in ["blue", "red"]:
                    r = trial(seed, w, c, phase == "local")
                    print(json.dumps(r), file=out, flush=True)
                    print(seed, w, c, r["status"], r["gap"], flush=True)
