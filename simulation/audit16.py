from replay16 import *
import numpy as np


def main():
    d = R / "esl16"
    dec = json.loads((d / "decisions.json").read_text())
    h = json.loads((d / "history.json").read_text())["writes"]
    bank = rows("rig16_0.jsonl") + rows("rig16_1.jsonl")
    refs = {r["run"] for r in bank if r["seed"] < 1610}
    targets = {r["run"] for r in bank if r["seed"] >= 1610 and good(r)}
    assert len(dec) == len(targets) * 48
    for x in dec:
        assert x["run"] in targets and set(x["refs"]).issubset(refs)
        assert bool(x["refs"]) == (x["action"] in ["cal", "both"])
        for j in x["why"].get("read", []):
            assert h[j]["run"] not in targets | refs
    pairs = defaultdict(list)
    c = Counter()
    for r in bank:
        p = R / r["run"]
        with np.load(p / "physics.npz") as q:
            idx = json.loads((p / "layout.json").read_text())["block0"]
            dz = float(q["qpos"][-1, idx + 2] - q["qpos"][40, idx + 2])
        prefix = "reference" if r["seed"] < 1610 else "target"
        c[prefix + "_lift"] += int(dz > 0.05)
        c[prefix + "_wall"] += r["wall"]
        c[prefix + "_sim"] += r["t"]
        if good(r):
            pairs[(r["seed"], r["gain"])].append(r)
    for k, v in pairs.items():
        if k[0] < 1610 or len(v) != 2:
            continue
        c["pairs"] += 1
        c["equal_after_round"] += int(len({round(sense(r["err"])[0]) for r in v}) == 1)
        c["equal_depth"] += int(v[0]["d415depth"] == v[1]["d415depth"])
    c["distinct_train_runs_in_early"] = len(
        {x["run"] for x in h[:16]}
        | {k for x in h[:16] for r in x["probes"].values() for k in r["refs"]}
    )
    print(c)
    (d / "audit.json").write_text(json.dumps(c))


if __name__ == "__main__":
    main()
