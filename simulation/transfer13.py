"""Apply the gated model after acquisition to different V12 approach intents only."""
from probe13 import *
from servo13 import Servo


def updated():
    train = samples(folder("fused11", "p3"))
    init = adapt = fit(train)["6"]
    for line in (root / "restore13.jsonl").read_text().splitlines():
        r = json.loads(line)
        if r["mode"] != "adaptive":
            continue
        s = samples(root / r["run"])
        if len(s) < 9:
            continue
        cut = 2 * len(s) // 3
        candidate = fit(np.vstack([train, s[:cut]]))["6"]
        accept = loss(s[cut:], candidate) < loss(s[cut:], adapt) and loss(
            train, candidate
        ) <= 1.1 * loss(train, adapt)
        assert r["accepted"] == accept
        if accept:
            adapt = candidate
        train = np.vstack([train, s])
    return init, adapt


def test():
    init, current = updated()
    with (root / "reuse13.jsonl").open("x") as out:
        for i in (26, 35):
            for k in "ABC":
                key = k + str(i)
                src = (
                    "frozen12"
                    if (root / "frozen12" / key / "run.json").exists()
                    else "recover12"
                )
                x, q = goal(key, src)
                for mode, m in [("old", None), ("fixed", init), ("updated", current)]:
                    a = Arm(
                        dict(
                            initial=i,
                            suite12=k,
                            servo=mode,
                            coeff=m.tolist() if m is not None else [],
                            recover=True,
                        )
                    )
                    err = ""
                    t = time.perf_counter()
                    try:
                        a.grip(-1)
                        a.go(x, q)
                    except ValueError as exc:
                        err = str(exc)
                    finally:
                        a.close()
                    rows = load(a.run / "servo.json")
                    print(
                        json.dumps(
                            dict(
                                mode=mode,
                                case=key,
                                source=src,
                                goal=x.tolist(),
                                quat=q.tolist(),
                                run=a.run.name,
                                steps=len(rows),
                                mm=1000 * np.linalg.norm(x - a.data["eef"]),
                                error=err,
                                changed=sum(r["command"] != r["base"] for r in rows),
                                wall=time.perf_counter() - t,
                            )
                        ),
                        file=out,
                        flush=True,
                    )


if __name__ == "__main__":
    test()
