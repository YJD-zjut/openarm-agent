"""Simulation only. Precompute counterfactual branches for fair on-demand replay."""
import random, json, sys
from load15b import HERE, collect


def design():
    jobs = []
    for g in [1.6, 1.9, 3, 3.6]:
        for seed, masses in [(1600, [40, 120]), (1601, [40, 120])] + [
            (s, [55, 105]) for s in range(1610, 1616)
        ]:
            for m in masses:
                jobs.append((seed, m, g, 45))
    random.Random(16001).shuffle(jobs)
    return jobs


if __name__ == "__main__":
    shard = int(sys.argv[1])
    assert shard in (0, 1)
    with (HERE / "runs" / f"rig16_{shard}.jsonl").open("x") as f:
        for seed, m, g, w in design()[shard::2]:
            r = collect(seed, m / 1000, g, w)
            print(json.dumps(r), file=f, flush=True)
            print(seed, m, g, r["status"], flush=True)
