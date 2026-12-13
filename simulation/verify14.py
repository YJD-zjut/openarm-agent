"""Read only pre-rendered RGB. Both instructions for every branch."""
from pathlib import Path
import base64, json, random, time, subprocess
from agent import local

root = Path("runs")
dest = root / "verify14"


def payload(i, choice, t, receipt, near):
    frames = [
        root / "windows14" / f"{i}{choice}-before.png",
        root / "windows14" / f"{i}{choice}-after.png",
    ]
    prefix = "First image before and last image after the action. "
    if near:
        frames.insert(1, root / "cross14" / str(i) / "close.png")
        prefix += "Middle image shows the same two cans before the action from another camera, in the same left-to-right order. "
    if t:
        if receipt:
            prefix += f"Previous unverified selection for {t}: {choice}. "
        query = f"Was the {t} lifted? Use visual evidence. Reply with exactly Y for yes, N for no, or U if unsure."
    else:
        query = "Which can was lifted? Reply only L for originally left, R for originally right, or U if unsure."
    parts = [
        dict(
            type="image_url",
            image_url=dict(
                url="data:image/png;base64," + base64.b64encode(f.read_bytes()).decode()
            ),
        )
        for f in frames
    ]
    parts.append(dict(type="text", text=prefix + query))
    return dict(
        model="qwen4",
        messages=[dict(role="user", content=parts)],
        temperature=0,
        reasoning_effort="none",
        max_tokens=16,
    )


if __name__ == "__main__":
    dest.mkdir()
    jobs = [
        (i, c, t, r, v)
        for i in range(8)
        for c in "LR"
        for t in ["alphabet soup", "tomato sauce", ""]
        for r in [False, True]
        for v in [False, True]
        if t or not (r or v)
    ]
    random.Random(1422).shuffle(jobs)
    (dest / "freeze.json").write_text(
        json.dumps(
            dict(
                commit=subprocess.check_output(
                    ["git", "rev-parse", "HEAD"], text=True
                ).strip(),
                jobs=jobs,
            )
        )
    )
    with (dest / "log.jsonl").open("x") as out:
        for j, (i, c, t, r, v) in enumerate(jobs):
            q = payload(i, c, t, r, v)
            (dest / f"{j}.request.json").write_text(json.dumps(q))
            start = time.perf_counter()
            raw = local(q)
            wall = time.perf_counter() - start
            (dest / f"{j}.response.json").write_text(json.dumps(raw))
            pred = raw["choices"][0]["message"]["content"].strip()
            print(
                json.dumps(
                    dict(
                        j=j,
                        scene=i,
                        choice=c,
                        target=t,
                        prior=r,
                        near=v,
                        pred=pred,
                        wall=wall,
                        usage=raw["usage"],
                    )
                ),
                file=out,
                flush=True,
            )
