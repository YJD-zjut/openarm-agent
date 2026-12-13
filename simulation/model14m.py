"""Independent natural-language judgments on archived simulated RGB only."""
from pathlib import Path
import json, time, random, sys, os, socket, http.client, subprocess

R = Path("runs")
OUT = R / "control14m"


def read(p):
    return json.loads(p.read_text())


def lines(p):
    return list(map(json.loads, p.read_text().splitlines()))


def jobs():
    for r in lines(R / "verify14/log.jsonl"):
        i, c, t = r["scene"], r["choice"], r["target"]
        if r["prior"]:
            continue
        mode = "motion" if not t else "near" if r["near"] else "far"
        yield (i, c, t, mode), R / "verify14" / str(r["j"]), r["wall"]
    for r in lines(R / "cross14/model/log.jsonl"):
        if r["scene"] < 8 and r["arm"] == "solo":
            yield (r["scene"], "", r["target"], "id"), R / "cross14/model" / r[
                "key"
            ], r["wall"]


def original(p, suffix):
    return read(Path(str(p) + "." + suffix + ".json"))


def gateway(path, *args):
    if os.environ.get("RUA_REPLAY_API_KEY") and args:
        import requests

        host = os.environ["RUA_REPLAY_BASE"].rstrip("/")
        assert host.startswith("https://")
        try:
            r = requests.post(
                host + "/" + path,
                headers={"Authorization": "Bearer " + os.environ["RUA_REPLAY_API_KEY"]},
                json=args[0],
                timeout=210,
                allow_redirects=False,
            )
            return (r.status_code, r.json() if r.status_code == 200 else {})
        except requests.RequestException:
            return 0, {}
    with socket.socket(socket.AF_UNIX) as s:
        s.connect(os.environ["XDG_RUNTIME_DIR"] + "/rua14m.sock")
        s.sendall((json.dumps([path, *args]) + "\n").encode())
        if path != "quit":
            return json.load(s.makefile("rb"))


def local(q):
    conn = http.client.HTTPConnection("127.0.0.1", 11439, timeout=240)
    try:
        conn.request(
            "POST",
            "/v1/chat/completions",
            json.dumps(q),
            {"Content-Type": "application/json"},
        )
        r = conn.getresponse()
        return r.status, json.load(r)
    finally:
        conn.close()


def run(tag, model, effort, limit, modes, api="local"):
    d = OUT / tag
    d.mkdir(parents=True, exist_ok=True)
    todo = [(k, str(p)) for k, p, _ in jobs() if k[3] in modes]
    random.Random(141401).shuffle(todo)
    meta = dict(model=model, effort=effort, limit=limit, api=api, todo=todo)
    f = d / "freeze.json"
    if f.exists():
        assert read(f) == json.loads(json.dumps(meta))
    else:
        f.write_text(json.dumps(meta))
    for j, (k, p) in enumerate(todo):
        dest = d / f"{j}.response.json"
        if dest.exists():
            continue
        q = original(p, "request")
        assert len(q["messages"]) == 1 and q["messages"][0]["role"] == "user"
        q.update(model=model, reasoning_effort=effort, max_tokens=limit)
        if api != "local":
            q.pop("temperature")
            q["max_completion_tokens"] = q.pop("max_tokens")
        req = d / f"{j}.request.json"
        if req.exists():
            assert q == read(req)
        else:
            req.write_text(json.dumps(q))
        start = time.perf_counter()
        code, raw = local(q) if api == "local" else gateway(api, q)
        wall = time.perf_counter() - start
        if code != 200 or "choices" not in raw:
            print(
                "HTTP",
                code,
                list(raw)[:6] if isinstance(raw, dict) else "unavailable",
                flush=True,
            )
            break
        dest.write_text(json.dumps(dict(raw=raw, wall=wall)))
        if j % 8 == 0:
            print(
                tag,
                j,
                raw.get("model"),
                raw["choices"][0]["finish_reason"],
                raw.get("usage"),
                flush=True,
            )


if __name__ == "__main__":
    run(
        sys.argv[1],
        sys.argv[2],
        sys.argv[3],
        int(sys.argv[4]),
        sys.argv[5].split(","),
        *sys.argv[6:],
    )
