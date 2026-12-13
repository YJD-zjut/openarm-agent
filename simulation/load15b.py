"""Simulation rig. Only local RGB-D guides the grasp."""
from general09 import Body, Monitor, np, HERE
from state05 import gap
import hashlib, time, json, sys


def collect(seed, mass, gain, width):
    rng = np.random.default_rng(seed)
    obj = [*rng.uniform([-0.009, -0.131, -0.04], [-0.004, -0.126, 0.04]), "blue"]
    t = time.perf_counter()
    s = Body(
        dict(
            objects=[obj],
            shapes09=[["box", [width * 0.001, 0.084, 0.052]]],
            mass=mass,
            gain=gain,
            free_yaw08=True,
            window04=True,
            seed=seed,
            search_seed=3,
            predict09=True,
        )
    )
    s.monitor = Monitor()
    row = dict(
        width=width, seed=seed, grams=round(mass * 1000), gain=gain, run=s.run.name
    )
    try:
        s.get_robot_snapshot()
        for name in ["d415", "d435"]:
            rgb, z, _ = s.frames[name]
            for k, a in [
                ("rgb", rgb),
                ("depth", z),
                ("mm", np.rint(z * 1000).astype("i4")),
            ]:
                row[name + k] = hashlib.sha256(a.tobytes()).hexdigest()
        if len(s.views["d415"]) != 1:
            raise ValueError("ambiguous")
        row["view"] = s.views["d415"][0]
        opt = s.preview(s.snap, "d415", 0)["options"][0]
        r = s.dispatch("execute_grasp_attempt", preview_id=opt["preview_id"])
        row.update(status=r["status"], reason=r.get("reason"))
    except (ValueError, IndexError) as e:
        row["status"] = str(e)
    finally:
        st = s.get_robot_state()
        row.update(
            gap=gap(st) * 1000,
            t=st["sim_time"],
            err=(s.d.ctrl[8:15] - s.d.qpos[9:16]).tolist(),
        )
        s.close()
    row["wall"] = time.perf_counter() - t
    return row


if __name__ == "__main__":
    phase = sys.argv[1]
    with (HERE / "runs" / ("load15b" + phase + ".jsonl")).open("x") as f:
        import random

        jobs = [
            (seed, mass, gain, width)
            for seed in range(1550, 1562)
            for gain in [3, 1.6]
            for width in [44, 46]
            for mass in [0.04, 0.12]
        ]
        random.Random(151401).shuffle(jobs)
        if phase == "dev":
            jobs = [
                (s, m, g, 44)
                for s in [1500, 1522]
                for g in [3, 2]
                for m in [0.04, 0.12]
            ]
        assert phase in ["dev", "test"]
        for job in jobs:
            r = collect(*job)
            print(json.dumps(r), file=f, flush=True)
            print(job, r["status"], r.get("reason"), flush=True)
