"""Prefix replay with original observations. Never replay subsequent decisions."""
from study import *
from evaluate import read
from cartesian import solutions


def restore(sim, source, cut):
    f = HERE / "runs" / source
    ev = read(f / "events.json")
    hist = (
        read(f / f"{cut}.request.json")["messages"]
        if (f / f"{cut}.request.json").exists()
        else read(f / "history.json")
    )
    calls = {c["id"]: c for c in ev["calls"] if c["i"] < cut}
    tmp = dict(observations=[], search=[])
    ids = {}
    diff = []
    for i in range(cut):
        msg = read(f / f"{i}.response.json")["choices"][0]["message"]
        for c in msg.get("tool_calls", []):
            old = calls[c["id"]]["result"]
            n = c["function"]["name"]
            a = json.loads(c["function"]["arguments"])
            if n == "get_robot_snapshot":
                res = perform(sim, n, a, "D", tmp)
                for k in K:
                    for ext in [".png", ".npy"]:
                        name = old["snapshot_id"] + k + ext
                        if (sim.run / (sim.snap + k + ext)).read_bytes() != (
                            f / name
                        ).read_bytes():
                            diff.append([i, k, ext])
                    _, _, T = sim.frames[k]
                    sim.frames[k] = (
                        np.asarray(Image.open(f / (old["snapshot_id"] + k + ".png"))),
                        np.load(f / (old["snapshot_id"] + k + ".npy")),
                        T,
                    )
                sim.snap = old["snapshot_id"]
            elif n == "query_pose":
                res = solutions(sim, **a)
                assert len(res["candidates"]) == len(old["candidates"])
                for x, y in zip(res["candidates"], old["candidates"]):
                    assert x["T_base_tcp"] == y["T_base_tcp"]
                    ids[y["plan_id"]] = x["plan_id"]
            else:
                if "plan_id" in a:
                    a["plan_id"] = ids[a["plan_id"]]
                if "preview_id" in a:
                    a["preview_id"] = ids[a["preview_id"]]
                try:
                    res = perform(sim, n, a, "D", tmp)
                except Exception as exc:
                    if str(exc)[:220] != old.get("error"):
                        raise
                    continue
                if "preview_id" in old:
                    ids[old["preview_id"]] = res["preview_id"]
                if "attempt_id" in old:
                    assert old["status"] == res["status"] and old.get(
                        "reason"
                    ) == res.get("reason")
    past = read(f / "operations.json")[: len(sim.ops)]
    assert past[-1]["actual_after"]["sim_time"] == sim.d.time
    sim.ops[:] = past
    t, q, v, u, c = zip(*sim.trace)
    n = len(t)
    saved = np.load(f / "physics.npz")
    checks = {
        k: float(np.max(np.abs(saved[k][:n] - a)))
        for k, a in zip(["time", "qpos", "qvel", "ctrl"], [t, q, v, u])
    }
    assert (
        not any(checks.values())
        and json.loads(json.dumps(c)) == read(f / "contacts.json")[:n]
    )
    for p in f.glob("*.json"):
        if len(p.stem) == 32 and read(p)["sim_time"] <= sim.d.time:
            for file in f.glob(p.stem + "*"):
                (sim.run / file.name).write_bytes(file.read_bytes())
    state = np.empty(mj.mj_stateSize(sim.m, mj.mjtState.mjSTATE_INTEGRATION))
    mj.mj_getState(sim.m, sim.d, state, mj.mjtState.mjSTATE_INTEGRATION)
    np.save(sim.run / "integration.npy", state)
    put(
        sim.run / "prefix.json",
        dict(
            source=source,
            cut=cut,
            frames=n,
            max_abs=checks,
            render_file_differences=diff,
            contacts_equal=True,
            history=hist,
        ),
    )
    return hist, ev["observations"][: len(tmp["observations"])]


if __name__ == "__main__":
    for src, cut in [
        ("613b2325b9034d18b3d9c61dc5932db2", 5),
        ("06bd22840b5c48ab9d4e0318541fb05d", 12),
    ]:
        s = Sim(read(HERE / "runs" / src / "config.json"))
        try:
            restore(s, src, cut)
            print(s.run.name, len(s.trace), s.snap)
        finally:
            s.close()
