"""Archived configurations only. No env, stepping, or generation."""
import json
from pathlib import Path
import mujoco as mj
import numpy as np
from r01_a11_guard import Track, scan, precheck, inward, reserve

ROOT = Path("../../R01")


def shadow():
    m = mj.MjModel.from_xml_path(str(ROOT / "first/compiled-input.xml"))
    d = mj.MjData(m)
    for k in ["3302-1", "3302-0", "release", "jaw"]:
        run = Path("runs") / json.loads((ROOT / f"audit2/{k}.json").read_text())["run"]
        trace = list(
            map(json.loads, (run / "evaluation/trace.jsonl").read_text().splitlines())
        )
        track = Track()
        history = []
        for e in map(
            json.loads, (run / "evaluation/boundary.jsonl").read_text().splitlines()
        ):
            n = 0
            loaded = track.facts["opposed_recent"] and e["action"] != "release"
            if loaded and track.anchor is None:
                track.anchor = track.prev.copy()
            if e["cmd"]:
                if k == "release" and e["action"] == "release":
                    reject(precheck, track.facts, e["cmd"])
                    print("historical release refused", x["objects"][21]["clearance"])
                    continue
                precheck(track.facts, e["cmd"])
            for t in trace[e["start"] : e["end"]]:
                d.qpos[:] = t["state"][1 : 1 + m.nq]
                mj.mj_fwdPosition(m, d)
                rows, x = scan(m, d, set(range(2, 18)))
                n += len(rows)
                err = track.update(x, e["action"], loaded)
                assert not err, (t["step"], err, x["fingers"])
                x.update(facts=track.facts, action=e["action"])
                history.append(json.loads(json.dumps(x)))
            if k.startswith("3302") and e["action"] == "carry":
                b = "21" if k == "3302-1" else "19"
                assert assess(history[9:], b)["reason"] == "eligible"
                assert (
                    assess(history[9:], "19" if b == "21" else "21")["reason"]
                    == "non_target_lift"
                )
                print("label swap", b, assess(history[9:], b))
                positive(d, m, x)
            print(k, e["action"], e["end"], n, track.facts)


from r01_a11_guard import budget
from r01_a11_score import assess, extension
from copy import deepcopy
import http.client, tempfile, time
from unittest.mock import patch
from types import SimpleNamespace
import r01_a11 as agent


def reject(fn, *a):
    try:
        fn(*a)
    except ValueError:
        return
    raise AssertionError(fn)


def positive(d, m, x):
    a, b = d.geom_xpos[[69, 72]]
    v = b - a
    p = a + 0.002 * v / np.linalg.norm(v)
    assert inward(m, d, 69, 0, p, v, 0)
    assert not inward(m, d, 69, 0, p, -v, 0)
    assert not inward(m, d, 69, 0, 2 * a - p, v, 0)
    assert not inward(m, d, 69, 0, p + d.geom_xmat[69].reshape(3, 3)[:, 0], v, 0)
    r = json.loads(json.dumps(x))
    r.update(time=1, ctrl=[0, 0], error=None)
    t = [
        dict(
            r,
            time=1 + j * 0.002,
            index=[j // 25 + 1, j % 25 + 1] if j < 125 else [5, 26],
            terminal=j == 125,
        )
        for j in range(126)
    ]
    body = str(x["fingers"][0][1])
    assert extension(r, t, body) == "short_hold"
    t[60]["fingers"] = []
    assert extension(r, t, body) == "unknown_contact"
    t[0]["ctrl"] = [0.02, 0]
    reject(extension, r, t, body)


def synthetic():
    a = (14, 19, True)
    b = (17, 19, True)

    def sample(hits, links=(1,), z=0):
        return dict(fingers=hits, objects={19: dict(links=links, rel=[0, 0, z])})

    for hits in [[a, b], [b, a], [a]]:
        assert not Track().update(sample(hits), "close", False)
    for hits in [
        [a, (16, 21, True)],
        [(16, 21, True), a],
        [(12, 19, False)],
        [(5, 19, False)],
        [(14, 1, False)],
    ]:
        assert Track().update(sample(hits), "close", False)
    tr = Track()
    for _ in range(2):
        assert not tr.update(sample([a, b]), "close", False)
    precheck(tr.facts, dict(grip=-1))
    assert not deepcopy(tr).update(sample([a]), "release", False)
    tr.anchor = tr.prev.copy()
    for hits, links, z in [([], [], 0), ([a, b], [22], 0), ([a, b], [], 0.009)]:
        assert deepcopy(tr).update(sample(hits, links, z), "carry", True)
    assert not tr.update(sample([]), "close", False)
    assert not tr.update(sample([a, b]), "close", False)
    reject(precheck, tr.facts, dict(xyz=[], quat=[]))
    for cap in [189, 375]:
        for cmd in [dict(grip=1), dict(xyz=[], quat=[]), dict(maintain=5)]:
            n = cap - reserve(cmd) - (0 if "maintain" in cmd else 5)
            budget(cap, n, cmd)
            reject(budget, cap, n + 1, cmd)
    reject(budget, 400, 10, dict(grip=1))
    print("synthetic contacts, loss/recontact, release, payload, budget PASS")


def mock():
    with tempfile.TemporaryDirectory() as root:
        with np.load("runs/d303d375d3a74277bc4341fb8ad7438a/1.npz") as packet:
            data = dict(packet)
        data.update(contact_facts=json.dumps(Track().facts))
        arm = SimpleNamespace(
            data=data,
            run=Path(root),
            locked=False,
            i=2,
            wait_seconds=30,
            gap=lambda: float(np.ptp(data["jaw"])),
        )

        def frame(cmd):
            arm.i += 1
            if cmd:
                data.update(steps=int(data["steps"]) + reserve(cmd))

        arm.frame = frame
        s = agent.Local(arm, "01")
        q = dict(
            snapshot_id=s.snapshot["snapshot_id"], x=147, y=220, camera="agentview"
        )
        p = agent.point(s, q)
        print("archived pixel", p["world_m"])
        assert np.allclose(p["world_m"], [0.07181999, -0.09802517, 0.06432615])
        assert agent.point(s, dict(q, x=0, y=0))["edge_or_missing"]
        reject(agent.point, s, dict(q, x=True))
        reject(agent.point, s, dict(q, snapshot_id="old"))
        z = data["agentview_z"]
        old = z[220, 147]
        z[220, 147] = 0
        reject(agent.point, s, q)
        z[220, 147] = old
        sequence = [
            ("surface_point", q),
            ("read_body_state", {}),
            ("move", dict(frame="world", xyz_m=[0, 0, 0.2], yaw_world_rad=0)),
            ("surface_point", q),
            ("observe", {}),
            ("gripper", dict(command="close")),
            ("gripper", dict(command="open")),
            None,
        ]
        original = http.client.HTTPConnection.request
        response = http.client.HTTPConnection.getresponse

        def request(c, method, url, body, headers):
            if url in ("/apply-template", "/tokenize"):
                return original(c, method, url, body, headers)
            assert url == "/v1/chat/completions"
            w = json.loads(body)
            if len(sequence) == 4:
                assert "stale_snapshot" in w["messages"][-1]["content"]
            c.synthetic = True
            c.raw = body

        def receive(c):
            if not getattr(c, "synthetic", False):
                return response(c)
            entry = sequence.pop(0)
            n = json.loads(
                next(s.arm.run.glob("*.jsonl")).read_text().splitlines()[-1]
            )["expected"]
            print("mock", entry[0] if entry else "final", n)
            m = dict(role="assistant", content="done")
            if entry:
                m.update(
                    content="",
                    tool_calls=[
                        dict(
                            id="t" + str(len(sequence)),
                            type="function",
                            function=dict(
                                name=entry[0], arguments=json.dumps(entry[1])
                            ),
                        )
                    ],
                )
            reply = dict(
                model="qwen4",
                usage=dict(prompt_tokens=n, completion_tokens=1, total_tokens=n + 1),
                choices=[
                    dict(message=m, finish_reason="tool_calls" if entry else "stop")
                ],
            )
            return SimpleNamespace(status=200, read=lambda: json.dumps(reply).encode())

        with patch.object(http.client.HTTPConnection, "request", request), patch.object(
            http.client.HTTPConnection, "getresponse", receive
        ):
            assert agent.trial(s, agent.TASK["01"], time.monotonic() + 900) == "done"
            assert not sequence and s.current()["steps"] == 88
            sequence.append(None)
            assert agent.trial(s, agent.TASK["02"], time.monotonic() + 900) == "done"
            assert s.current()["steps"] == 88
        data.update(steps=359)
        assert (
            s.actor("short", "gripper", dict(command="close"))["remaining_actor_steps"]
            == 11
        )
        assert s.actor("private", "_evaluation", {})["status"] == "not_started"
        data.update(steps=358)
        assert (
            s.actor("exact", "gripper", dict(command="close"))["status"]
            == "motion_completed"
        )
        assert s.actor("read", "observe", {})["body"]["remaining_actor_steps"] == 0
        data.update(
            contact_facts=json.dumps(
                dict(empty=False, opposed_recent=True, supported=False)
            )
        )
        assert (
            s.extend()["status"] == "motion_completed" and s.current()["steps"] == 375
        )
        s.close()
        print("mock transport, tool feedback, metric, stale, actor budget PASS")


def journal():
    # Exercise real Bound, Scope, sealed journal, and ACK on repeated static
    # archived poses, with a synthetic clock. Never call the integrator.
    from r01_a11_guard import A1Scope
    from r01_ack import confirm, REV

    m = mj.MjModel.from_xml_path(str(ROOT / "first/compiled-input.xml"))
    d = mj.MjData(m)
    trace = Path("runs/d303d375d3a74277bc4341fb8ad7438a/evaluation/trace.jsonl")
    states = [r["state"] for r in map(json.loads, trace.read_text().splitlines())]
    sim = SimpleNamespace(
        model=SimpleNamespace(_model=m), data=SimpleNamespace(_data=d), step=None
    )
    env = SimpleNamespace(
        sim=sim, env=SimpleNamespace(control_timestep=0.05, model_timestep=0.002)
    )
    with tempfile.TemporaryDirectory() as root:
        run = Path(root)
        folder = run / "evaluation"
        folder.mkdir()
        a = A1Scope(env, folder / "boundary.jsonl")
        start = 0
        for name, action, cmd, n, idx in [
            ("init", "reset", None, 10, 10),
            ("c", "close", dict(grip=1), 12, 79),
            ("e", "carry", dict(maintain=5), 5, 79),
        ]:
            a.begin((name, REV), action, None, start, cmd)
            d.qpos[:] = states[idx - 1][1 : 1 + m.nq]
            mj.mj_fwdPosition(m, d)
            for i in range(n):
                a.step = i + 1
                for j in range(25):
                    a.sub = j + 1
                    a.sample(d, (a.step, a.sub))
                    d.time += 0.002
                a.boundary(start + i + 1)
            proof = json.loads(a.finish(start + n, ""))
            if cmd:
                confirm(
                    run,
                    dict(execution=name, revision=REV),
                    cmd,
                    start,
                    dict(steps=start + n, error=""),
                    proof,
                )
            assert not a.block
            start += n
        print("static synthetic clock, sealed ACK PASS", start)


if __name__ == "__main__":
    agent.pins()
    shadow()
    synthetic()
    mock()
    journal()
    run = Path("runs") / json.loads((ROOT / "audit2/3501-0.json").read_text())["run"]
    pairs = [
        p
        for r in map(
            json.loads, (run / "evaluation/boundary.jsonl").read_text().splitlines()
        )
        for x in r["samples"]
        for p in x[-1]
        if p[3] == "palm"
    ]
    assert pairs and all(
        Track().update(dict(fingers=[(p[0], p[2], False)]), "move", False)
        for p in pairs
    )
    print("archived palm body labels refused", len(pairs))
