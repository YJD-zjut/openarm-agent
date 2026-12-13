"""Read RGB only. All priors crossed independently of answers. No physical actions."""
import base64, json, random, itertools, time, subprocess
from pathlib import Path
from agent import local


def ask(folder, target, view, prior):
    parts = []
    for name in ["far"] if view == "first" else ["far", view]:
        image = base64.b64encode((folder / (name + ".png")).read_bytes()).decode()
        parts.append(
            dict(type="image_url", image_url=dict(url="data:image/png;base64," + image))
        )
    parts.append(
        dict(
            type="text",
            text=f"Identify the {target} among the two cans. Images are in time order. Their left/right ordering stays the same. Previous unverified selection: {prior}. Use visual evidence. Reply with exactly L for the left can, R for the right can or U if unsure.",
        )
    )
    return dict(
        model="qwen4",
        messages=[dict(role="user", content=parts)],
        temperature=0,
        reasoning_effort="none",
        max_tokens=16,
    )


if __name__ == "__main__":
    root = Path("runs/identity14")
    dest = Path("runs/decisions14")
    dest.mkdir()
    order = [
        (i, t, v, p)
        for i, t in itertools.product(range(16), ("alphabet soup", "tomato sauce"))
        for v in ("first", "far", "close", "side")
        for p in (["none"] if v == "first" else ["none", "L", "R"])
    ]
    random.Random(14023).shuffle(order)
    (dest / "freeze.json").write_text(
        json.dumps(
            dict(
                commit=subprocess.check_output(
                    ["git", "rev-parse", "HEAD"], text=True
                ).strip(),
                order=order,
            )
        )
    )
    with (dest / "log.jsonl").open("x") as out:
        for j, (i, t, v, p) in enumerate(order):
            payload = ask(root / str(i), t, v, p)
            (dest / f"{j}.request.json").write_text(json.dumps(payload))
            start = time.perf_counter()
            try:
                raw = local(payload)
            except Exception as e:
                raw = dict(error=str(e))
            cost = time.perf_counter() - start
            (dest / f"{j}.response.json").write_text(json.dumps(raw))
            a = (raw.get("choices") or [{}])[0].get("message", {}).get("content") or ""
            row = dict(
                id=j,
                scene=i,
                target=t,
                view=v,
                prior=p,
                pred=a.strip() if a.strip() in ("L", "R", "U") else "invalid",
                wall=cost,
                usage=raw.get("usage"),
            )
            print(json.dumps(row), file=out, flush=True)
            if j % 40 == 0:
                print(j, cost, flush=True)
