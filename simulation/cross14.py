"""Exploratory replication on new yaws and a second object pair."""
from pathlib import Path
from copy import deepcopy
import json, random, sys, time, subprocess

sets = [("alphabet soup", "tomato sauce"), ("ketchup", "bbq sauce")]
root = Path("runs/cross14")


def capture():
    from capture14 import scene

    root.mkdir()
    for j, pair in enumerate(sets):
        for s in range(4):
            for swap in range(2):
                scene(
                    root / str(j * 8 + s * 2 + swap),
                    1440 + s * 2,
                    swap,
                    tuple(k.replace(" ", "_") for k in pair),
                    22.5,
                )


def run():
    from decisions14 import ask, local

    out = root / "model"
    out.mkdir()
    rng = random.Random(13021)
    cases = [(i, t) for i in range(16) for t in sets[i // 8]]
    rng.shuffle(cases)
    (out / "freeze.json").write_text(
        json.dumps(
            dict(
                cases=cases,
                commit=subprocess.check_output(
                    ["git", "rev-parse", "HEAD"], text=True
                ).strip(),
            )
        )
    )
    with (out / "log.jsonl").open("x") as f:
        for j, (i, t) in enumerate(cases):
            first = None
            arms = ["carry", "blind", "warn", "dialog", "solo"]
            rng.shuffle(arms)
            for arm in ["initial"] + arms:
                prior = first if arm in ("carry", "warn") else "none"
                req = ask(
                    root / str(i), t, "first" if arm == "initial" else "close", prior
                )
                parts = req["messages"][0]["content"]
                parts[-1]["text"] = parts[-1]["text"].replace(
                    "two cans", "two packaged products"
                )
                if arm == "warn":
                    parts[-1][
                        "text"
                    ] += " The previous selection is derived from the first image. Do not count it as additional visual evidence."
                if arm == "initial":
                    start = deepcopy(req["messages"])
                if arm == "solo":
                    parts.pop(0)
                if arm == "dialog":
                    parts.pop(0)
                    parts[-1][
                        "text"
                    ] = f"Now use the additional view to identify the {t}. Left/right order is unchanged. Reply only L, R or U."
                    req["messages"] = (
                        start
                        + [dict(role="assistant", content=first)]
                        + req["messages"]
                    )
                key = f"{j}-{arm}"
                (out / (key + ".request.json")).write_text(json.dumps(req))
                ts = time.perf_counter()
                resp = local(req)
                elapsed = time.perf_counter() - ts
                (out / (key + ".response.json")).write_text(json.dumps(resp))
                a = resp["choices"][0]["message"]["content"]
                if arm == "initial":
                    first = a
                print(
                    json.dumps(
                        dict(
                            key=key,
                            scene=i,
                            target=t,
                            arm=arm,
                            wall=elapsed,
                            pred=a.strip()
                            if a.strip() in ("L", "R", "U")
                            else "invalid",
                            usage=resp["usage"],
                        )
                    ),
                    file=f,
                    flush=True,
                )


if __name__ == "__main__":
    {"capture": capture, "run": run}[sys.argv[1]]()
