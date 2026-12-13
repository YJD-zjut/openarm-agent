"""Independent interpolation and extrapolation probes."""
import random, json
from load15b import collect, HERE

if __name__ == "__main__":
    jobs = [
        (s, m, g, 48) for s in range(1570, 1576) for g in (2.4, 4) for m in (0.06, 0.10)
    ]
    random.Random(15770).shuffle(jobs)
    with (HERE / "runs/load15btransfer.jsonl").open("x") as f:
        for job in jobs:
            r = collect(*job)
            print(json.dumps(r), file=f, flush=True)
            print(job, r["status"], flush=True)
