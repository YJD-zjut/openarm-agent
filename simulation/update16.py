from replay16 import *


def main():
    base, h = train()
    old = rows("rig16_0.jsonl") + rows("rig16_1.jsonl")
    raw = rows("follow16_0.jsonl") + rows("follow16_1.jsonl")
    assert len(raw) == len({r["run"] for r in raw}) == 44
    probes = [r for r in raw if r["seed"] < 1630 and good(r)]
    updated = append(h.copy(), probes, base, [r for r in old if r["seed"] < 1610])
    test = [r for r in raw if r["seed"] >= 1632]
    refs = [r for r in raw if 1630 <= r["seed"] < 1632]
    policies = {k: [] for k in ["reuse", "reread", "cal", "both", "rule"]}
    policies.update(
        memory=h, memory_new=updated, learn=h, updated=updated, recent=updated[len(h) :]
    )
    evaluate(test, refs, base, updated, policies, "update16")


if __name__ == "__main__":
    main()
