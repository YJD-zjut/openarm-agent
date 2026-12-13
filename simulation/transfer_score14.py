"""After model calls only. Oracle used for scoring or explicitly marked reference."""
from analysis14 import *
from cross14 import sets, root
from reuse14 import pair, decide


def main():
    raw = [json.loads(l) for l in (root / "model/log.jsonl").read_text().splitlines()]
    assert len(raw) == 192
    truth = [
        labels(i, root, [t.replace(" ", "_") for t in sets[i // 8]]) for i in range(16)
    ]
    d = {(x["scene"], x["target"], x["arm"]): x["pred"] for x in raw}
    result = {}
    for group in range(2):
        for arm in ["initial", "blind", "carry", "warn", "dialog", "solo"]:
            c = Counter()
            for i in range(8 * group, 8 * group + 8):
                for t, y in truth[i].items():
                    p = d[i, t, arm]
                    a = d[i, t, "initial"]
                    c["correct"] += int(p == y)
                    c["wrong"] += int(p in ("L", "R") and p != y)
                    c["unknown_invalid"] += int(p not in ("L", "R"))
                    c["fixed"] += int(a in ("L", "R") and a != y and p == y)
                    c["lost"] += int(a == y and p != y)
            subset = [x for x in raw if x["arm"] == arm and x["scene"] // 8 == group]
            c["seconds"] = round(sum(x["wall"] for x in subset), 2)
            c["input"] = sum(x["usage"]["prompt_tokens"] for x in subset)
            result[str(group) + arm] = dict(c)
            print(group, arm, *c.values())
    train = read(Path("runs/reuse14.json"))
    rows = train["rows"]
    tests = [pair(root / str(i)) for i in range(8)]
    for i in range(16):
        features = pair(base / str(i))
        for t, y in labels(i).items():
            proto = features["LR".index(y)]
            rows.append(
                dict(
                    mode="privileged_label",
                    train=i,
                    target=t,
                    choices=[decide(proto, p) for p in tests],
                )
            )
    for k in sorted(set(x["mode"] for x in rows)):
        sub = [r for r in rows if r["mode"] == k]
        c = Counter()
        for row in sub:
            for j, p in enumerate(row["choices"]):
                c[
                    "correct"
                    if p == truth[j][row["target"]]
                    else "unknown"
                    if p == "U"
                    else "wrong"
                ] += 1
        result[k] = dict(c)
        print(k, dict(c))
    result["lookup_batch_s"] = train["seconds"]
    (root / "metrics.json").write_text(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
