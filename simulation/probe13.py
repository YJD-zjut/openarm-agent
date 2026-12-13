"""Paired initial approach replay. No closing, evaluation labels or task reward."""
from response12 import fit, samples, np, Path, json, time
from bridge11 import Arm, R

root = Path("runs")


def load(p):
    return json.loads(p.read_text())


def folder(group, key):
    return root / load(root / group / key / "run.json")["run"]


def goal(k, src=None):
    h = load(
        folder(src or ("engine13" if k != "A17" else "resume13"), k) / "history.json"
    )
    plans = {}
    for m in h:
        if m["role"] == "tool":
            for p in json.loads(m["content"]).get("options", []):
                plans[p["preview_id"]] = p
        for c in m.get("tool_calls") or []:
            f = c["function"]
            if f["name"] == "execute_grasp_attempt":
                p = plans[json.loads(f["arguments"])["preview_id"]]
                return (
                    np.array(p["contact_m"]) + [0, 0, 0.085],
                    R.from_euler("ZX", [p["yaw_rad"], np.pi]).as_quat(),
                )
    raise ValueError(k)


def loss(x, m):
    return float(
        np.linalg.norm(np.c_[x[:, :3], 100 * x[:, 3:6]] @ m - x[:, 6:], axis=1).mean()
    )


def main(recover=False, pd=False):
    start = time.perf_counter()
    train = samples(folder("fused11", "p3"))
    init = adapt = fit(train)["6"]
    with (
        root
        / ("pd13.jsonl" if pd else "restore13.jsonl" if recover else "servo13.jsonl")
    ).open("x") as out:
        for k in ("A8", "B8", "C8", "D8", "B17", "C17", "D17", "A17"):
            x, q = goal(k)
            for mode, m in (
                [("pd", None)]
                if pd
                else [
                    ("old", None),
                    ("feedback", None),
                    ("fixed", init),
                    ("adaptive", adapt),
                ]
            ):
                if recover and m is None:
                    continue
                t = time.perf_counter()
                a = Arm(
                    dict(
                        suite12=k[0],
                        initial=int(k[1:]),
                        servo=mode,
                        recover=recover,
                        coeff=[] if m is None else m.tolist(),
                    )
                )
                err = ""
                try:
                    a.grip(-1)
                    a.go(x, q)
                except ValueError as exc:
                    err = str(exc)
                finally:
                    a.close()
                rows = load(a.run / "servo.json")
                result = dict(
                    case=k,
                    mode=mode,
                    run=a.run.name,
                    goal=x.tolist(),
                    quat=q.tolist(),
                    steps=len(rows),
                    error=err,
                    mm=1000 * np.linalg.norm(x - a.data["eef"]),
                    changed=sum(r["base"] != r["command"] for r in rows),
                    fallback=sum(r["fallback"] for r in rows),
                    wall=time.perf_counter() - t,
                )
                if mode == "adaptive" and len(rows) >= 9:
                    t = time.perf_counter()
                    s = samples(a.run)
                    cut = 2 * len(s) // 3
                    candidate = fit(np.vstack([train, s[:cut]]))["6"]
                    hold = s[cut:]
                    old, new = loss(hold, adapt), loss(hold, candidate)
                    accept = new < old and loss(train, candidate) <= 1.1 * loss(
                        train, adapt
                    )
                    if accept:
                        adapt = candidate
                    train = np.vstack([train, s])
                    result.update(
                        validation=[old, new],
                        accepted=accept,
                        update_s=time.perf_counter() - t,
                    )
                print(json.dumps(result), file=out, flush=True)
    print("elapsed", time.perf_counter() - start)


if __name__ == "__main__":
    import sys

    main("--recover" in sys.argv, "--pd" in sys.argv)
