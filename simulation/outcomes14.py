"""Post-hoc named body changes in separate benchmark interpreter."""
from oracle13 import OffScreenRenderEnv, Path, json, report
import numpy as np

root = Path("runs")
records = [json.loads(l) for l in (root / "branches14.jsonl").read_text().splitlines()]
assert len(records) == 16
with (root / "effects14.jsonl").open("x") as out:
    for i in range(8):
        f = root / "cross14" / str(i)
        env = OffScreenRenderEnv(
            bddl_file_name=str(f / "task.bddl"),
            camera_heights=384,
            camera_widths=384,
            camera_depths=True,
        )
        try:
            env.seed(101)
            env.reset()
            for r in records:
                if r["scene"] != i:
                    continue
                item = report(env, root / r["run"])
                changes = item["objects"]
                result = []
                for a, b in [
                    ("alphabet_soup", "tomato_sauce"),
                    ("tomato_sauce", "alphabet_soup"),
                ]:
                    p = changes[a + "_1"]
                    if (
                        p["end"][2] - p["start"][2] > 0.05
                        and changes[b + "_1"]["shift_mm"] <= 10
                    ):
                        result.append(a.replace("_", " "))
                print(
                    json.dumps(dict(scene=i, choice=r["choice"], lift=result, **item)),
                    file=out,
                    flush=True,
                )
        finally:
            env.close()
