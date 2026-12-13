"""Offline only. Independent named-body outcomes are opened after generation."""
from model14m import R, OUT, jobs, lines, read, original
from collections import Counter, defaultdict
from pathlib import Path
import json


def stats(rows):
    a = Counter()
    for r in rows:
        u = r["usage"]
        if "reasoning_tokens" not in u.get("completion_tokens_details", {}):
            a["missing_reasoning"] += 1
        if "cached_tokens" not in u.get("prompt_tokens_details", {}):
            a["missing_cached"] += 1
        a.update(
            dict(
                requests=1,
                wall=r["wall"],
                input=u["prompt_tokens"],
                output=u["completion_tokens"],
                cached=u.get("prompt_tokens_details", {}).get("cached_tokens", 0),
                reasoning=u.get("completion_tokens_details", {}).get(
                    "reasoning_tokens", 0
                ),
                length=int(r["finish"] == "length"),
            )
        )
    return dict(a)


def load(last=False):
    data = defaultdict(dict)

    def add(tag, key, mode, raw, wall, path):
        k = tuple(key[:3]) + (mode,)
        assert k not in data[tag]
        c = raw["choices"][0]
        answer = (c["message"].get("content") or "").strip()
        if last and answer:
            answer = answer.splitlines()[-1].strip()
        data[tag][k] = dict(
            answer=answer
            if answer
            in (("L", "R", "U") if mode in ("motion", "id") else ("Y", "N", "U"))
            else "invalid",
            wall=wall,
            usage=raw["usage"],
            finish=c["finish_reason"],
            model=raw["model"],
            path=str(path),
        )

    for k, p, t in jobs():
        add("orig", k, k[-1], original(p, "response"), t, p)
    for tag in ["dup", "long", "high", "long2", "high2", "astra"]:
        d = OUT / tag
        if not d.exists():
            continue
        cloud = tag == "astra"
        freeze = read(d / "freeze.json")
        for j, job in enumerate(freeze if cloud else freeze["todo"]):
            key, p = job[:2]
            path = d / f"{j}.response.json"
            if not path.exists():
                continue
            raw = read(path)
            req = read(d / f"{j}.request.json")
            assert req["messages"] == original(p, "request")["messages"]
            target = (
                "astra_" + job[2]
                if cloud
                else {"dup": "orig", "long2": "long", "high2": "high"}.get(tag, tag)
            )
            mode = (
                "dup"
                if (job[3] if cloud else tag in ["dup", "long2", "high2"])
                else key[-1]
            )
            add(target, key, mode, raw["raw"], raw["wall"], path)
    return data


def score(last=False):
    truth = {
        (r["scene"], r["choice"]): r["lift"][0] for r in lines(R / "effects14.jsonl")
    }
    assert len(truth) == 16
    answers = []
    metrics = {}
    for tag, entries in load(last).items():
        metrics[tag] = {"actual": stats(entries.values())}
        for method, modes in [
            ("far", ["far"]),
            ("near", ["near"]),
            ("repeat", ["dup"]),
            ("agree", ["near", "dup"]),
            ("split", ["id", "motion"]),
        ]:
            tally = Counter()
            calls = []
            pairs = defaultdict(list)
            for (i, c), label in truth.items():
                for t in ["alphabet soup", "tomato sauce"]:
                    parts = [
                        entries.get(
                            (i, "" if m == "id" else c, "" if m == "motion" else t, m)
                        )
                        for m in modes
                    ]
                    if not all(parts):
                        continue
                    a = [r["answer"] for r in parts]
                    if "invalid" in a:
                        y = "invalid"
                    elif len(a) == 1:
                        y = a[0]
                    elif "U" in a:
                        y = "U"
                    elif method == "agree":
                        y = a[0] if a[0] == a[1] else "U"
                    else:
                        y = "Y" if a[0] == a[1] else "N"
                    outcome = (
                        {"Y": "TP", "N": "FN", "U": "Upos", "invalid": "invalid_pos"}
                        if t == label
                        else {
                            "Y": "FP",
                            "N": "TN",
                            "U": "Uneg",
                            "invalid": "invalid_neg",
                        }
                    )[y]
                    tally[outcome] += 1
                    pairs[i, c].append(outcome)
                    calls.extend(parts)
                    answers.append(
                        dict(
                            group=tag,
                            method=method,
                            scene=i,
                            side=c,
                            target=t,
                            truth=t == label,
                            answer=y,
                            category=outcome,
                            parts=parts,
                        )
                    )
            if calls:
                metrics[tag][method] = dict(
                    counts=dict(tally),
                    pair_correct=sum(set(v) == {"TP", "TN"} for v in pairs.values()),
                    yes_both=sum(set(v) == {"TP", "FP"} for v in pairs.values()),
                    logical=stats(calls),
                )
    for name, x in [("scores", metrics), ("cases", answers)]:
        (OUT / (name + ("_last" if last else "") + ".json")).write_text(
            json.dumps(x, indent=2)
        )
    for tag, x in metrics.items():
        print(
            tag,
            x["actual"]["requests"],
            [
                (m, y["counts"], y["pair_correct"])
                for m, y in x.items()
                if m != "actual"
            ],
        )


if __name__ == "__main__":
    score()
    score(True)
