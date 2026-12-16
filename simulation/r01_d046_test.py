"""Zero integration. Synthetic worker packets over archived states, no model requests."""
import json, time, tempfile, http.client
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import patch
from copy import deepcopy
import numpy as np
import mujoco as mj
import r01_a11 as agent
import r01_d046 as w
from r01_a11_score import evidence, assess, extension, read
from r01_api import resolve
from r01_reconcile import REV, digest
from servo13 import Servo

OLD = Path("runs/4d90dbf7f0d14b51bdf7174f6325fa0f")
HOLD = Path("runs/f524ae331aea4674acfe0522a5f13ce7")
model = mj.MjModel.from_xml_path(str(OLD / "actual.xml"))
trace = read(OLD / "evaluation/trace.jsonl")


def packet(i):
    with np.load(OLD / f"{i}.npz") as d:
        return dict(d)


def reject(f, *a):
    try:
        f(*a)
    except (RuntimeError, ValueError):
        return
    raise AssertionError(f)


class Fake(agent.First):
    window46 = True

    def __init__(self, root, no_transfer=False):
        self.run = Path(root)
        self.no_transfer = no_transfer
        self.locked = False
        self.i = 0
        self.moves = 0
        folder = self.run / "evaluation"
        folder.mkdir()
        d = mj.MjData(model)
        sim = NS(model=NS(_model=model), data=NS(_data=d), step=None)
        robot = NS(
            controller=NS(goal_pos=np.zeros(3), goal_ori=np.eye(3)),
            gripper=NS(current_action=np.zeros(2)),
        )
        env = NS(
            sim=sim, env=NS(control_timestep=0.05, model_timestep=0.002), robots=[robot]
        )
        self.a = a = w.Window(env, folder / "boundary.jsonl")
        a.attach(env, Servo({}), 375)
        a.g = -1.0
        a.measured = lambda: self.data
        self.n = 0
        self.segment(("init", REV), "reset", None, 10, 1)

    def segment(self, key, mode, cmd, n, idx):
        a = self.a
        a.begin(key, mode, None, self.n, cmd)
        a.input46 = [0.0] * 7
        d = a.d
        d.qpos[:] = trace[9]["state"][1 : 1 + model.nq]
        mj.mj_fwdPosition(model, d)
        with (a.path.parent / "trace.jsonl").open("a") as f:
            for i in range(n):
                a.step = i + 1
                for j in range(25):
                    a.sub = j + 1
                    a.sample(d, (a.step, a.sub))
                    d.time += 0.002
                self.n += 1
                a.boundary(self.n)
                print("{}", file=f)
        self.data = packet(idx)
        a.post54 = n == 54
        if self.no_transfer and a.post54:
            a.env.robots[0].controller.goal_pos = None
        err = w.ERROR if a.post54 else ""
        self.data.update(
            steps=np.array(self.n), time=np.array(d.time), error=np.array(err)
        )
        if a.cap == 172 and self.moves == 3:
            self.data["eef"] = np.array(cmd["xyz"])
        self.data["boundary"] = a.finish(self.n, err)
        self.i += 1

    def frame(self, payload):
        if payload is None:
            self.data.update(
                {k: v for k, v in packet(3).items() if k.startswith(agent.CAMS)}
            )
            self.i += 1
            return
        key, center, cmd = payload
        assert center is None
        self.moves += 1
        if self.a.cap == 172:
            n, idx = [(36, 2), (54, 4), (1, 4)][self.moves - 1]
            self.segment(tuple(key), "move", cmd, n, idx)
        else:
            self.segment(
                tuple(key),
                "move",
                cmd,
                54 if self.moves == 1 else 1,
                4 if self.moves == 1 else 2,
            )


def check_variants(a):
    assert w.partial(a)
    for key, val in [
        ("source46", "other"),
        ("events", [[12]]),
        ("errors", ["clock"]),
        ("scans", 1349),
        ("action", "carry"),
        ("late", [1]),
    ]:
        assert not w.partial(dict(a, **{key: val}))
    for key, val in [("steps", 53), ("first", {"part": "palm"}), ("loaded", True)]:
        assert not w.partial(dict(a, receipt=dict(a["receipt"], **{key: val})))
    x = deepcopy(a)
    x["samples"][1][3].append([12, None])
    assert not w.partial(x)
    print("post54 only, 53, palm, missing scan, clock, late, loaded DENY")


def run(ro):
    with tempfile.TemporaryDirectory() as tmp:
        arm = Fake(tmp, ro)
        s = agent.Local(arm, "S5")
        q = dict(snapshot_id=s.snapshot["snapshot_id"], camera="agentview", x=95, y=170)
        old = agent.point(s, q)
        assert "no direct" in old["types"]["world_delta_m"]
        for mode in ("world", "current_tcp", "snapshot_tcp"):
            a = dict(
                frame=mode,
                xyz_m=old["world_m" if mode == "world" else "tcp_delta_m"],
                yaw_world_rad=0,
            )
            if mode == "snapshot_tcp":
                a.update(snapshot_id=q["snapshot_id"])
            assert np.allclose(
                resolve(a, s.current(), s.snapshot)["xyz"], old["world_m"]
            )
        move = dict(frame="world", xyz_m=[-0.1, -0.238, 0.22], yaw_world_rad=0)
        seq = [
            ("surface_point", q),
            ("move", move),
            ("read_body_state", {}),
            ("observe", {}),
        ]
        if not ro:
            seq.append(("move", dict(move, xyz_m=packet(2)["eef"].tolist())))
        seq.append(None)
        req = http.client.HTTPConnection.request
        get = http.client.HTTPConnection.getresponse

        def send(c, method, url, body, headers):
            if url in ("/apply-template", "/tokenize"):
                return req(c, method, url, body, headers)
            assert url == "/v1/chat/completions"
            wire = json.loads(body)
            c.mock = True
            assert "ketchup" not in str(wire) and "state46" not in str(wire)
            if arm.moves == 1:
                msg = next(
                    m for m in wire["messages"] if m.get("tool_call_id") == "id2"
                )
                r = json.loads(msg["content"])
                assert (
                    r["status"] == "partial"
                    and r["actual_steps"] == 54
                    and r["reason"] == w.ERROR
                )
                assert (
                    r["body"]["remaining_actor_steps"] == 306
                    and r["original_move"] == move
                )
                assert ("move" in [t["function"]["name"] for t in wire["tools"]]) != ro
                reject(agent.point, s, q)

        def receive(c):
            if not getattr(c, "mock", False):
                return get(c)
            item = seq.pop(0)
            n = read(next(arm.run.glob("*.jsonl")))[-1]["expected"]
            m = dict(role="assistant", content="done")
            if item:
                m.update(
                    content="",
                    tool_calls=[
                        dict(
                            type="function",
                            id="id" + str(len(s.seen) + 1),
                            function=dict(name=item[0], arguments=json.dumps(item[1])),
                        )
                    ],
                )
            resp = dict(
                model="qwen4",
                usage=dict(prompt_tokens=n, completion_tokens=1, total_tokens=n + 1),
                choices=[
                    dict(message=m, finish_reason="tool_calls" if item else "stop")
                ],
            )
            return NS(status=200, read=lambda: json.dumps(resp).encode())

        with patch.object(http.client.HTTPConnection, "request", send), patch.object(
            http.client.HTTPConnection, "getresponse", receive
        ):
            assert agent.trial(s, agent.TASK["01"], time.monotonic() + 900) == "done"
        assert not seq and s.readonly == ro and arm.moves == (1 if ro else 2)
        reject(s.actor, "id2", "move", move)
        if ro:
            assert (
                s.actor("blocked", "move", move)["reason"] == "locked"
                and arm.moves == 1
            )
            reject(
                arm.a.begin,
                ("new", REV),
                "move",
                None,
                64,
                dict(xyz=[0, 0, 0.2], quat=[1, 0, 0, 0]),
            )
        else:
            assert s.log.op == 2
        hist = evidence(arm.run / "evaluation", arm.n, s.prefix46)
        rows = w.journal(arm.run)
        check_variants(rows[1])
        hist[252]["fingers"] = [[12, 21, False]]
        reject(w.score_history, arm.run / "evaluation", hist, s.prefix46)
        rows[1]["samples"][1][2] += 1
        for file in (arm.a.path, arm.a.journal):
            file.write_text("".join(json.dumps(x) + "\n" for x in rows))
        reject(w.check_prefix, arm.run, s.prefix46)
        print(
            "read_only",
            ro,
            "dispatches",
            arm.moves,
            "prefix",
            len(s.prefix46),
            "wire+ACK+score PASS",
        )
        s.close()


def extra():
    with tempfile.TemporaryDirectory() as tmp:
        arm = Fake(tmp)
        arm.a.cap = 172
        s = agent.Local(arm, "S4")
        w.witness(s)
        assert arm.moves == 3 and s.actor_limit == 172
        s.close()
        print("synthetic S4 3 dispatches exact pinned commands, no model PASS")
    with tempfile.TemporaryDirectory() as tmp:
        arm = Fake(tmp)
        s = agent.Local(arm, "S5")
        move = dict(frame="world", xyz_m=[-0.1, -0.238, 0.22], yaw_world_rad=0)
        s.limit = 63
        assert (
            s.actor("short", "move", move)["reason"] == "insufficient_segment_budget"
            and arm.moves == 0
        )
        s.limit = 64
        assert s.actor("exact", "move", move)["status"] == "partial"
        arm.a.d.qvel[0] = 1
        s.limit = 370
        assert s.actor("drift", "move", move)["status"] == "unknown"
        assert s.actor("retry", "move", move)["status"] == "unknown" and arm.a.op == 1
        s.close()
        print(
            "53 refused, 54 accepted, changed velocity denied before integration, quarantined PASS"
        )


if __name__ == "__main__":
    extra()
    agent.pins()
    h = evidence(HOLD / "evaluation", 98)
    h = h[next(i for i, x in enumerate(h) if x["terminal"]) :]
    assert (
        assess(h[:-126], "21")["reason"] == "eligible"
        and extension(h[-127], h[-126:], "21") == "short_hold"
    )
    print("old witness 98 eligible short_hold")
    run(False)
    run(True)
