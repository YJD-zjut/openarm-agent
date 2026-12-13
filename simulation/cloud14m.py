"""Crossover by layout. Archive clean images only. Limit 256 requests total."""
from model14m import *


def cloud():
    d = OUT / "astra"
    d.mkdir(exist_ok=True)
    todo = []
    for i in [5, 4, 0, 1, 6, 7, 3, 2]:
        chunk = [
            (k, str(p), effort, copy)
            for k, p, _ in jobs()
            if k[0] == i
            for effort in ["low", "high"]
            for copy in range(1 + (k[-1] == "near"))
        ]
        random.Random(140915 + i).shuffle(chunk)
        todo.extend(chunk)
    assert len(todo) == 256
    f = d / "freeze.json"
    if f.exists():
        assert read(f) == json.loads(json.dumps(todo))
    else:
        f.write_text(json.dumps(todo))
    for j, (k, p, effort, copy) in enumerate(todo):
        dest = d / f"{j}.response.json"
        if dest.exists():
            continue
        q = original(p, "request")
        assert len(q["messages"]) == 1 and q["messages"][0]["role"] == "user"
        q = dict(
            model="gpt-6.3-astra",
            messages=q["messages"],
            reasoning_effort=effort,
            max_completion_tokens=4096,
        )
        (d / f"{j}.request.json").write_text(json.dumps(q))
        t = time.perf_counter()
        code, raw = gateway("chat/completions", q)
        wall = time.perf_counter() - t
        if code != 200 or "choices" not in raw:
            print(
                "HTTP",
                code,
                list(raw)[:6] if isinstance(raw, dict) else str(raw)[:30],
                flush=True,
            )
            break
        dest.write_text(json.dumps(dict(raw=raw, wall=wall)))
        print(
            j,
            effort,
            raw.get("model"),
            raw["choices"][0]["finish_reason"],
            raw.get("usage"),
            round(wall, 2),
            flush=True,
        )
        if "6.3" not in raw.get("model", ""):
            break


if __name__ == "__main__":
    cloud()
