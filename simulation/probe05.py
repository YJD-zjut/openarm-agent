"""Isolated snapshot diagnostics. No access to private physics through prompts."""
from judge04 import inputs, PROMPT, K, local, put, HERE, clock, json, Path
from state05 import SEM, enrich, estimate

CURRENT = PROMPT.replace("两次观测与动作回执", "当前观测")
ARMS = ["S0", "S1", "S2", "M0", "M4", "V", "Q"]


def payload(f, arm):
    hist, _ = inputs(f, "B2")
    content = hist[1]["content"]
    data = json.loads(content[0]["text"][len(PROMPT) :])
    if arm != "S0":
        if arm != "V":
            hist[0]["content"] += SEM
        if arm not in ("S1", "V"):
            for key in ["before", "after"]:
                enrich(data[key])
        if arm in ("M0", "V", "Q"):
            data = {"after": data["after"]}
            content = content[:1] + content[-2 * len(K) :]
            if arm == "V":
                data = {}
            if arm == "Q":
                a = data["after"]
                data = {k: a[k] for k in ("slide_m", "encoder_nominal_gap_m")}
                content = content[:1]
        if arm == "M4":  # retain prior text and residuals, drop earlier RGB
            content = content[:1] + content[-2 * len(K) :]
        prompt = CURRENT if arm in ("M0", "V", "Q") else PROMPT
        content[0]["text"] = prompt + json.dumps(data, ensure_ascii=False)
        hist[1]["content"] = content
    return dict(
        model="qwen4",
        temperature=0,
        reasoning_effort="low",
        max_tokens=1024,
        messages=hist,
    )


def frozen(f, out, arms):
    out.mkdir(parents=True, exist_ok=True)
    p = payload(f, "S0")
    summary = json.loads(p["messages"][1]["content"][0]["text"][len(PROMPT) :])
    if not (out / "source.json").exists():
        put(
            out / "source.json",
            dict(
                run=f.name,
                order=arms,
                **estimate(summary["after"], summary["evidence"]),
            ),
        )
    for arm in arms:
        dest = out / arm
        if dest.exists():
            continue
        dest.mkdir()
        print(out.name, arm, flush=True)
        started = clock()
        data = payload(f, arm)
        put(dest / "request.json", data)
        t = clock()
        try:
            r = local(data)
        except Exception as exc:
            r = dict(error=str(exc))
        elapsed = clock() - t
        put(dest / "response.json", r)
        put(dest / "cost.json", dict(model_s=elapsed, wall_s=clock() - started))


if __name__ == "__main__":
    for i in [0, 1, 2]:
        src = HERE / "runs" / "desktop04" / f"judge{i}"
        f = HERE / "runs" / json.loads((src / "fixture.json").read_text())["run"]
        assert payload(f, "S0") == json.loads(
            (src / "B2" / "0.request.json").read_text()
        )
        frozen(f, HERE / "runs" / "dev05" / str(i), ["S1", "S2", "M0", "M4"])
