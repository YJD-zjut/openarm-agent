"""AFTER worker shutdown only. Never import from the motion backend."""
from oracle13 import OffScreenRenderEnv, Path, get_libero_path, TASKS, json, report

env = OffScreenRenderEnv(
    bddl_file_name=str(Path(get_libero_path("bddl_files")) / (TASKS["D"] + ".bddl")),
    camera_heights=384,
    camera_widths=384,
    camera_depths=True,
)
try:
    env.seed(101)
    env.reset()
    with Path("runs/payload14.jsonl").open("x") as out:
        for name in ("route14", "detour14"):
            for l in Path("runs", name + ".jsonl").read_text().splitlines():
                r = json.loads(l)
                f = Path("runs", r["run"])
                data = report(env, f)
                print(
                    json.dumps(
                        dict(series=name, key=r["key"], result=r["result"], **data)
                    ),
                    file=out,
                )
finally:
    env.close()
