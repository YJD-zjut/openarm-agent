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

    def poses():
        return {k: e.sim.data.body_xpos[i].copy() for k, i in e.obj_body_id.items()}

    final = poses()
    ok = bool(env.check_success())
    env.set_init_state(np.asarray(json.loads(lines[9])["state"]))
    initial = poses()
    return dict(
        run=folder.name,
        official=ok,
        logged=last["success"],
        objects={
            k: dict(
                start=initial[k].tolist(),
                end=v.tolist(),
                shift_mm=1000 * float(np.linalg.norm(v - initial[k])),
            )
            for k, v in final.items()
        },
    )


if __name__ == "__main__":
    import sys

    suite = sys.argv[1] if len(sys.argv) > 1 else "C"
    assert suite in ("C", "D")
    env = OffScreenRenderEnv(
        bddl_file_name=str(
            Path(get_libero_path("bddl_files")) / (TASKS[suite] + ".bddl")
        ),
        camera_heights=384,
        camera_widths=384,
        camera_depths=True,
    )
    try:
        env.seed(101)
        env.reset()
        for p in sorted(Path("runs").glob(f"*13/*{suite}*/run.json")):
            folder = Path("runs") / json.loads(p.read_text())["run"]
            if (folder / "events.json").exists():
                print(
                    json.dumps(dict(key=p.parent.name, **report(env, folder))),
                    flush=True,
                )
    finally:
        env.close()
