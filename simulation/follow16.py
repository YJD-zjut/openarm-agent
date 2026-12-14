"""Exploratory, disjoint transfer cohort following initial replay."""
from load15b import collect, HERE
import sys, random, json

if __name__ == "__main__":
    jobs = [
        (s, m, g, 45)
        for g in [1.6, 1.9, 3, 3.6]
        for s in [1620, 1621]
        for m in [65, 95]
    ]
    jobs += [
        (s, m, g, 45)
        for g in [1.75, 3.3]
        for s in range(1630, 1637)
        for m in ([40, 120] if s < 1632 else [60, 100])
    ]
    random.Random(1616).shuffle(jobs)
    j = int(sys.argv[1])
    with (HERE / "runs" / f"follow16_{j}.jsonl").open("x") as f:
        for job in jobs[j::2]:
            r = collect(job[0], job[1] / 1000, *job[2:])
            print(json.dumps(r), file=f, flush=True)
            print(job, r["status"], flush=True)
