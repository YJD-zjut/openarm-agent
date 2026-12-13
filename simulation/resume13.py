from suite12 import *
from trial11 import PandaTask, run

old = Path("runs/engine13")
root = Path("runs/resume13")
root.mkdir()
freeze = json.loads((old / "freeze.json").read_text())
(root / "freeze.json").write_text(json.dumps(freeze))
for k, i in freeze["order"]:
    key = f"{k}{i}"
    if (old / key / "run.json").exists():
        continue
    assert digest(V / (k + ".npy")) == freeze["manifest"][k]["sha"]
    text = (
        TASKS[k].split("/")[1].replace("_", " ")
        + ". Release, withdraw and verify the result."
    )
    t = time.monotonic()
    try:
        run(
            key, experiment=PandaTask(root, key, dict(initial=i, suite12=k), text, None)
        )
    except Exception:
        (root / (key + ".failure")).write_text(traceback.format_exc())
        traceback.print_exc()
    with (root / "cost.jsonl").open("a") as f:
        f.write(json.dumps(dict(case=key, elapsed=time.monotonic() - t)) + "\n")
