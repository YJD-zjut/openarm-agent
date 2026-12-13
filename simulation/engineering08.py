"""Engineering regression; not evidence about calibration learning."""
from active06 import Task, run, HERE
from time import perf_counter
from backend import Sim, put, pose, Rot, axes, table, half, np, read
from plan import fk
from research import profile
from timing04 import follow

ROOT = HERE / "runs" / "desktop08" / "engineering"


class Placement(Task):
    def setup(self):
        cfg, api, task, budget = super().setup()
        if self.g == "F2":
            cfg["free_yaw08"] = True
            for tool in api:
                if tool["function"]["name"] in (
                    "place_on_support",
                    "prepare_grasp_preview",
                ):
                    tool["function"][
                        "description"
                    ] += " 本任务最终偏航未指定，允许规划器有限搜索绕Base Z轴的姿态，最多±45度。"
        return cfg, api, task, budget


def diagnose(i):
    s = Sim(profile("F2", "transfer", i))
    record = dict(run=s.run.name, attempts=[])
    try:
        s.get_robot_snapshot()
        opt = s.prepare_grasp_preview(alternatives=True, destination=[0.30, -0.09])[
            "options"
        ][0]
        record["preview"] = opt
        s.dispatch("execute_grasp_attempt", preview_id=opt["preview_id"])
        s.get_robot_snapshot()
        xy = np.array([0.30, -0.09])
        surface = table + axes[:, 2] * half[2]
        z = surface[2] - np.dot(axes[:2, 2], xy - surface[:2]) / axes[2, 2]
        T = fk(s.d)
        T[:3, 3] = [*xy, z + 0.121]
        seed = s.d.qpos[9:16]
        rng = np.random.default_rng(789)
        for initial in [seed] + list(rng.uniform(*s.m.jnt_range[9:16].T, size=(12, 7))):
            p = s.planner.ik(T, initial)
            result = "no_solution"
            if p is not None:
                result = "blocked" if s.planner.check(s.d, [seed, p]) else "carry_clear"
            record["attempts"].append(dict(initial=initial.tolist(), result=result))
        record["response"] = s.dispatch(
            "place_on_support",
            x_m=0.30,
            y_m=-0.09,
            snapshot_id=s.snap,
            after_operation=1,
        )["status"]
    finally:
        follow(s)
        s.close()
        put(ROOT / f"diagnostic{i}.json", record)


if __name__ == "__main__":
    ROOT.mkdir(parents=True)
    for i in [2502, 2508]:
        diagnose(i)
    for seed in [2502, 2508, 8501, 8502, 8503, 8504]:
        spec = ("F2", "transfer", seed, 12) if seed != 8504 else ("B2", "S07", seed, 10)
        agent = Placement(*spec)
        agent.slot = ROOT / str(seed)
        agent.slot.mkdir()
        run("eng" + str(seed), experiment=agent)
