"""Privileged diagnostic, run offline in the benchmark environment after policy exits."""
from pathlib import Path
from libero.libero import get_libero_path
from libero.libero.envs import OffScreenRenderEnv
from suite12 import TASKS
import numpy as np, json


def report(env, folder):
    lines = (folder / "evaluation/trace.jsonl").read_text().splitlines()
    last = json.loads(lines[-1])
    env.set_init_state(np.asarray(last["state"]))
    e = env.env
    site = "flat_stove_1_cook_region"
    bowl = "akita_black_bowl_1"
    xyz = e.sim.data.body_xpos[e.obj_body_id[bowl]]
    p = e.sim.data.get_site_xpos(site)
    obj = e.object_sites_dict[site]
    return dict(
        run=folder.name,
        official=bool(env.check_success()),
        logged=last["success"],
        bowl=xyz.tolist(),
        burner=p.tolist(),
        distance_xy_mm=float(np.linalg.norm((xyz - p)[:2]) * 1000),
        under=bool(obj.under(p, e.sim.data.get_site_xmat(site), xyz)),
        contact=bool(e.check_contact(e.get_object("flat_stove_1"), e.get_object(bowl))),
    )


if __name__ == "__main__":
    env = OffScreenRenderEnv(
        bddl_file_name=str(
            Path(get_libero_path("bddl_files")) / (TASKS["B"] + ".bddl")
        ),
        camera_heights=384,
        camera_widths=384,
        camera_depths=True,
    )
    try:
        env.seed(101)
        env.reset()
        for p in sorted(Path("runs").glob("*12/B*/run.json")):
            folder = Path("runs") / json.loads(p.read_text())["run"]
            if (folder / "events.json").exists():
                print(
                    json.dumps(dict(key=p.parent.name, **report(env, folder))),
                    flush=True,
                )
    finally:
        env.close()
