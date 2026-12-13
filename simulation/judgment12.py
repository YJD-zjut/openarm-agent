"""Passive sensor evidence paired study. No object state in requests."""
from agent import Sim, put, Path, local, spec, base64, json, time, Image
from temporal12 import evidence
from track12 import Track
import sys, subprocess

ROOT = Path("runs/judgment12")


def generate(extra=False):
    if not extra:
        ROOT.mkdir()
    for i in range(7, 10) if extra else range(6):
        j = i - 7 if extra else i % 3
        cfg = dict(
            objects=[
                [
                    0.025 + 0.012 * j,
                    -0.105 - 0.02 * j,
                    0.1 * j,
                    ["red", "blue", "orange"][j],
                ]
            ],
            shapes09=[
                ["fruit", [0.061 - j * 0.002, 0.061 - j * 0.002, 0.056 - j * 0.002]]
            ],
            seed=1210 + i,
        )
        f = ROOT / str(i)
        f.mkdir()
        s = Sim(cfg)
        if extra:
            # Intervention before measured window. Physical rolling resistance, no state edits.
            g = s.m.geom("block0__0")
            s.m.geom_condim[g.id] = 6
            g.friction[2] = 0.005
        put(
            f / "run.json",
            dict(run=s.run.name, rolling_after_450ms=0.005 if extra else None),
        )
        obs = []
        tr = Track()
        try:
            if i >= 3:
                s.step(12000)
            for a in range(11):
                if a:
                    s.step(100)
                s.get_robot_snapshot()
                t = time.perf_counter()
                item = tr.observe(*s.frames["d415"], "d415")
                obs.append(
                    dict(t=s.d.time, d415=item, dt=time.perf_counter() - t, snap=s.snap)
                )
            Image.fromarray(s.frames["d415"][0]).save(f / "now.png")
            put(f / "obs.json", obs)
        finally:
            s.close()
    if extra:
        return
    f = ROOT / "6"
    f.mkdir()
    (d,) = Path("runs").glob("dd0a2d*")
    put(f / "run.json", dict(run=d.name))
    seq = json.loads(
        (Path("runs") / ("robust12_" + d.name) / "observations.json").read_text()
    )
    stop = json.loads((d / "window.json").read_text())["T1"]["sample"] - 1
    rows = [
        dict(t=x["t"], d415=x["d435"], dt=x["d435_s"])
        for x in seq
        if stop - 100 <= x["index"] <= stop
    ]
    put(f / "obs.json", rows)
    h = json.loads((d / "history.json").read_text())
    imgs = [
        p
        for m in h
        if isinstance(m.get("content"), list)
        for p in m["content"]
        if p["type"] == "image_url"
    ]
    (f / "now.png").write_bytes(
        base64.b64decode(imgs[-1]["image_url"]["url"].split(",")[1])
    )


def summarize(f):
    a = evidence(json.loads((f / "obs.json").read_text()))
    return {k: v for k, v in a.items() if k != "status"} or {"data": "insufficient"}


def ask(f, mode):
    out = f / mode
    out.mkdir()
    info = summarize(f)
    prompt = "Assess the fruit-shaped object in the current image. Over the last second, was its center always within 2 mm of its current position? Reply with exactly one word: stable, moving, or unknown. A visual fit residual is not a guaranteed error bound."
    if mode == "given":
        prompt += (
            " Observed center displacement from the last sample (maximum over window), and surface fit statistics: "
            + json.dumps(info)
        )
    h = [
        dict(
            role="user",
            content=[
                dict(type="text", text=prompt),
                dict(
                    type="image_url",
                    image_url=dict(
                        url="data:image/png;base64,"
                        + base64.b64encode((f / "now.png").read_bytes()).decode()
                    ),
                ),
            ],
        )
    ]
    for i in range(2):
        req = dict(
            model="qwen4",
            messages=h,
            temperature=0,
            reasoning_effort="low",
            max_tokens=1024,
        )
        if mode == "optional" and not i:
            req["tools"] = [
                spec(
                    "motion_evidence",
                    "Read the maximum measured center displacement from the final sample over the last second and surface fit statistics.",
                )
            ]
        put(out / f"{i}.request.json", req)
        t = time.perf_counter()
        res = local(req)
        put(out / f"{i}.response.json", dict(s=time.perf_counter() - t, response=res))
        if "choices" not in res:
            break
        m = res["choices"][0]["message"]
        h.append(m)
        if not m.get("tool_calls"):
            break
        calls = m["tool_calls"]
        if (
            len(calls) != 1
            or calls[0]["function"]["name"] != "motion_evidence"
            or json.loads(calls[0]["function"]["arguments"]) != {}
        ):
            break
        h.append(
            dict(role="tool", tool_call_id=calls[0]["id"], content=json.dumps(info))
        )
    print(f.name, mode, str(h[-1]["content"])[:24], flush=True)


if __name__ == "__main__":
    if sys.argv[1] == "extra":
        generate(True)
    elif sys.argv[1] == "generate":
        generate()
    else:
        for i in range(10):
            for j in range(3):
                ask(ROOT / str(i), ["static", "given", "optional"][(i + j) % 3])
