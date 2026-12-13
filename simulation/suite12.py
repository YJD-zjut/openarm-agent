"""Freeze LIBERO inputs once, then execute independent episodes in balanced order."""
from pathlib import Path
import sys, json, hashlib, subprocess, time, traceback
import numpy as np

BASE = Path(__file__).resolve().parents[2]
V = BASE / "v12"
TASKS = dict(
    A="libero_spatial/pick_up_the_black_bowl_next_to_the_cookie_box_and_place_it_on_the_plate",
    B="libero_goal/put_the_bowl_on_the_stove",
    C="libero_object/pick_up_the_alphabet_soup_and_place_it_in_the_basket",
    D="libero_object/pick_up_the_butter_and_place_it_in_the_basket",
)
IDS = [8, 17, 26, 35, 44]


def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def prepare():
    import torch

    lib = next((BASE / "v10/benchmark/lib").glob("python*/site-packages/libero/libero"))
    V.mkdir(exist_ok=True)
    m = {}
    for k, t in TASKS.items():
        p = lib / "init_files" / (t + ".pruned_init")
        b = lib / "bddl_files" / (t + ".bddl")
        a = np.asarray(torch.load(p, weights_only=False))
        assert len(a) > max(IDS)
        f = V / (k + ".npy")
        with f.open("xb") as out:
            np.save(out, a, allow_pickle=False)
        m[k] = dict(
            task=t, sha=digest(f), original=digest(p), bddl=digest(b), shape=a.shape
        )
        print(k, a.shape)
    (V / "manifest.json").write_text(json.dumps(m, indent=2))


def batch(name):
    from trial11 import PandaTask, run

    root = Path("runs") / name
    root.mkdir()
    m = json.loads((V / "manifest.json").read_text())
    keys = list(TASKS)
    order = [(k, i) for j, i in enumerate(IDS) for k in keys[j % 4 :] + keys[: j % 4]]
    (root / "freeze.json").write_text(
        json.dumps(
            dict(
                commit=subprocess.check_output(
                    ["git", "rev-parse", "HEAD"], text=True
                ).strip(),
                manifest=m,
                order=order,
                weights=(V / "model.sha256").read_text(),
            ),
            indent=2,
        )
    )
    for k, i in order:
        key = f"{k}{i}"
        assert digest(V / (k + ".npy")) == m[k]["sha"] and TASKS[k] == m[k]["task"]
        text = (
            TASKS[k].split("/")[1].replace("_", " ")
            + ". Release, withdraw and verify the result."
        )
        t = time.monotonic()
        try:
            run(
                key,
                experiment=PandaTask(root, key, dict(initial=i, suite12=k), text, None),
            )
        except Exception:
            (root / (key + ".failure")).write_text(traceback.format_exc())
            traceback.print_exc()
        with (root / "cost.jsonl").open("a") as f:
            f.write(json.dumps(dict(case=key, elapsed=time.monotonic() - t)) + "\n")


if __name__ == "__main__":
    if sys.argv[1] == "prepare":
        prepare()
    else:
        batch(sys.argv[1])
