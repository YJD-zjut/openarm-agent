"""D046 only: paused single-writer simulation. No task labels."""
import json, os
import numpy as np
from scipy.spatial.transform import Rotation
from r01_reconcile import require, digest, REV
from r01_a11_guard import A1Scope, reserve

from r02_motion_criteria import criteria

ERROR = "endpoint_residual"


def residual(cmd, end):
    return dict(
        target_minus_actual_world_m=(np.array(cmd["xyz"]) - end["eef"]).tolist(),
        rotation_error_rad=float(
            (
                Rotation.from_quat(cmd["quat"]) * Rotation.from_quat(end["quat"]).inv()
            ).magnitude()
        ),
    )


def partial(a):
    if (a.get('cmd') or {}).get('continuation')=='contact_checked':
        from r03g2_carriage import partial as carried
        return carried(a)
    r = a["receipt"]
    if not (
        a.get("source46") == "post54"
        and a["error"] == ERROR
        and a["action"] == "move"
        and a["center"] is None
        and set(a["cmd"]) in ({"xyz", "quat"},{"xyz","quat","motion_criteria"})
        and r["status"] == "segment_finished"
        and not r["first"]
        and not r["loaded"]
        and not (a["errors"] or a["events"] or a["late"])
        and a["width"] == 25
        and r["steps"] == a["end"] - a["start"] == 54
        and a["scans"] == 1350
        and len(a["samples"]) == 1351
    ):
        return False
    for i, (k, j, t, hits) in enumerate(a["samples"]):
        if (
            hits != []
            or (k, j) != ((i // 25 + 1, i % 25 + 1) if i < 1350 else (54, 26))
            or not abs(t - 0.002 * (25 * a["start"] + i)) < 1e-8
        ):
            return False
    e = a["end46"]
    if not (
        e["empty"] is True
        and e["time"] == a["sim_time"]
        and np.isfinite([*e["eef"], *e["quat"], *e["jaw"]]).all()
    ):
        return False
    d = residual(a["cmd"], e)
    return bool(
        np.linalg.norm(d["target_minus_actual_world_m"]) >= criteria(a.get("motion_criteria"))["position_m"]
        or d["rotation_error_rad"] >= criteria(a.get("motion_criteria"))["rotation_rad"]
    )


def transferable(a):
    if (a.get('cmd') or {}).get('continuation')=='contact_checked':
        from r03g2_carriage import transferable as carried
        return carried(a)
    x = a.get("state46")
    if not x:
        return False
    for key, n in [
        ("ctrl", 9),
        ("goal_pos", 3),
        ("goal_ori", 9),
        ("jaw_target", 2),
        ("lag", 3),
    ]:
        if np.size(x[key]) != n or not np.isfinite(x[key]).all():
            return False
    return (
        x["time"] == a["sim_time"]
        and x["g"] in (-1.0, 1.0)
        and x["op"] == a["op46"]
        and x["empty"]
        and x["track"]["empty"]
        and x["actuator_target"] == x["ctrl"][-2:]
        and len(x["qvel"]) >= 9
        and len(x["qpos"]) >= 9
        and np.isfinite(x["qvel"] + x["qpos"]).all()
    )


def check_row(a):
    require(a["revision"] == REV and a["receipt"]["steps"] == a["end"] - a["start"])
    require(abs(a["sim_time"] - 0.05 * a["end"]) < 1e-8)
    require(
        a["decision46"] == ("new_check" if transferable(a) else "read_only")
        if partial(a)
        else a["decision46"] == "ordinary"
    )


def journal(run):
    raw = (run / "control/audit.jsonl").read_bytes()
    require(
        raw.endswith(b"\n") and raw == (run / "evaluation/boundary.jsonl").read_bytes()
    )
    return [json.loads(l) for l in raw.splitlines()]


def check_prefix(run, prefix):
    rows = journal(run)
    require([digest(a) for a in rows] == prefix)
    return rows


def init_prefix(run):
    (a,) = journal(run)
    check_row(a)
    require(
        a["receipt"]["execution"] == "init"
        and a["end"] == 10
        and a["start"] == 0
        and not a["error"]
        and a["receipt"]["status"] == "segment_finished"
        and a["op46"] == 0
    )
    return [digest(a)]


def verify(run, prefix, data, proof):
    rows = check_prefix(run, prefix + [proof["audit_hash"]])
    for i, a in enumerate(rows):
        check_row(a)
        require(a["op46"] == i)
        if i < len(rows) - 1 and a["error"]:
            require(partial(a) and transferable(a))
        if i and partial(rows[i - 1]):
            require(a["from46"] == digest(rows[i - 1]["state46"]))
            if a["end"] > a["start"]:
                cycle = a["cycle46"]
                require(cycle is not None)
                prev = rows[i - 1]["state46"]
                live = cycle["after_policy"]
                if rows[i-1]['cmd'].get('continuation')=='contact_checked':
                    require(prev['carriage']==live['carriage'] and prev['track']==live['track'])
                require(
                    all(
                        live[k] == prev[k]
                        for k in (
                            "pid",
                            "instance",
                            "controller",
                            "time",
                            "qpos",
                            "qvel",
                        )
                    )
                )
                require(live["op"] == i and len(cycle["input"]) == 7)
    end = rows[-1]["end46"]
    require(all(data[k].tolist() == end[k] for k in ("eef", "quat", "jaw", "time")))
    facts = json.loads(str(data["contact_facts"]))
    require(set(facts) == {"empty", "supported", "opposed_recent"})
    require(all(type(value) is bool for value in facts.values()))
    require(facts == end["contact_facts"])
    require(end["empty"] == facts["empty"])
    if partial(rows[-1]):
        raw = run / "evaluation/a11.jsonl"
        score_history(
            run / "evaluation",
            [json.loads(line) for line in raw.read_bytes().splitlines()],
            prefix + [proof["audit_hash"]],
        )
    prefix.append(proof["audit_hash"])
    return rows[-1]["decision46"]


def score_history(folder, scans, prefix):
    rows = check_prefix(folder.parent, prefix)
    offset = 0
    for i, a in enumerate(rows):
        check_row(a)
        require(a["op46"] == i and a["start"] == (rows[i - 1]["end"] if i else 0))
        if i and partial(rows[i - 1]):
            require(
                transferable(rows[i - 1])
                and a["from46"] == digest(rows[i - 1]["state46"])
            )
        r = a["receipt"]
        require(
            not r["first"] and not a["errors"] and r["status"] == "segment_finished"
        )
        n = r["steps"] * 25
        portion = scans[offset : offset + n + 1]
        require(len(portion) == n + 1)
        for j, x in enumerate(portion):
            require(x["key"] == [r["execution"], REV] and x["terminal"] == (j == n))
            require(
                x["index"] == ([j // 25 + 1, j % 25 + 1] if j < n else [r["steps"], 26])
            )
            if a["error"]:
                require(abs(x["time"] - (a["start"] * 25 + j) * 0.002) < 1e-8)
                if a['cmd'].get('continuation')=='contact_checked':
                    from r03g2_carriage import scan
                    require(scan(x,a))
                    continue
                require(
                    not x["fingers"]
                    and x["facts"]["empty"]
                    and not x["error"]
                    and x["action"] == "move"
                )
                require(not any(2 <= b <= 17 for p in x["pairs"] for b in p[2:4]))
        if a["error"]:
            require(partial(a))
        offset += n + 1
    require(offset == len(scans))


class Window(A1Scope):
    def attach(self, env, servo, cap):
        self.env = env
        self.servo = servo
        self.cap = cap
        self.op = -1
        self.prefix = []
        self.previous = None

    def memory(self):
        robot = self.env.robots[0]
        c = robot.controller
        state = dict(
            pid=os.getpid(),
            instance=id(self.d),
            controller=id(c),
            op=self.op,
            time=float(self.d.time),
            qpos=self.d.qpos.tolist(),
            qvel=self.d.qvel.tolist(),
            ctrl=self.d.ctrl.tolist(),
            goal_pos=np.asarray(c.goal_pos).tolist(),
            goal_ori=np.asarray(c.goal_ori).tolist(),
            jaw_target=np.asarray(robot.gripper.current_action).tolist(),
            lag=self.servo.lag.tolist(),
            g=self.g,
            jaw=self.d.qpos[7:9].tolist(),
            track=dict(self.track.facts),
            actuator_target=self.fixed.tolist(),
            empty=self.track.facts["empty"] and self.track.body is None,
        )
        if getattr(self,'continuous',False):
            state['carriage']=dict(body=self.track.body,air=bool(self.track.air),
                anchor=None if self.track.anchor is None else self.track.anchor.tolist(),
                prev=None if self.track.prev is None else self.track.prev.tolist())
        return state

    def begin(self, key, action, center, count, cmd=None):
        self.link = None
        if cmd is not None:
            check_prefix(self.path.parent.parent, self.prefix)
            if self.cap == 172:
                require(set(cmd) == {"xyz", "quat"} and count + 54 <= 172)
            else:
                from r03re_window import command_allowed
                require(command_allowed(cmd,count,getattr(self,"continuous",False)))
            if self.previous:
                require(
                    self.previous["decision46"] == "new_check"
                    and self.previous["end"] == count
                )
                self.link = digest(self.memory())
                require(self.link == digest(self.previous["state46"]))
        if cmd is not None and "motion_criteria" in cmd:
            self.motion_criteria=criteria(cmd["motion_criteria"])
        elif hasattr(self,"base_motion_criteria"):
            self.motion_criteria=criteria(self.base_motion_criteria)
        elif hasattr(self,"motion_criteria"):
            del self.motion_criteria
        self.op += 1
        self.cycle = None
        self.post54 = False
        super().begin(key, action, center, count, cmd)

    def sample(self, d, index, terminal=False):
        if self.link and index == (1, 1) and not terminal:
            self.cycle = dict(input=self.input46, after_policy=self.memory())
        return super().sample(d, index, terminal)

    def decorate(self, a):
        if getattr(self,"continuous",False) and self.track.body is not None and self.track.facts['supported']:
            from r04b_support import pair
            a["table_phases"]=pair(self)
        if 'watch_pixel' in (a.get('cmd') or {}):
            a['watch_result']=self.watch_result
        e = self.measured()
        a.update(
            op46=self.op,
            source46="post54" if self.post54 else "other",
            end46=dict(
                eef=e["eef"].tolist(),
                quat=e["quat"].tolist(),
                jaw=e["jaw"].tolist(),
                time=float(e["time"]),
                empty=self.track.facts["empty"] and self.track.body is None,
                contact_facts=dict(self.track.facts),
            ),
            from46=self.link,
            cycle46=self.cycle,
            decision46="ordinary",
        )
        self.previous = None
        if hasattr(self,"motion_criteria"):
            a["motion_criteria"]=criteria(self.motion_criteria)
        if partial(a):
            a["state46"] = self.memory()
            self.previous = a
            a["decision46"] = "new_check" if transferable(a) else "read_only"
        self.prefix.append(digest(a))
        return a["decision46"] == "new_check"


def witness(s):
    # Deterministic S4 only. Never invoked by the autonomous branch.
    from pathlib import Path
    from hashlib import sha256

    root = Path("runs/4d90dbf7f0d14b51bdf7174f6325fa0f")
    moves = []
    for i, h in [
        (2, "dddb8f94f85a3abd654335be45a2c88222210f16d03d5fee100964be35fbae29"),
        (4, "f7ab46fef46eb3c29a3053be0a0c72d887c1c638dede1c12697aef8a1ceac5b0"),
    ]:
        b = (root / f"{i}.response").read_bytes()
        require(sha256(b).hexdigest() == h)
        f = json.loads(b)["choices"][0]["message"]["tool_calls"][0]["function"]
        args = json.loads(f["arguments"])
        require(f["name"] == "move" and args["frame"] == "world")
        moves.append(args)
    require(
        s.actor(
            "metric",
            "surface_point",
            dict(
                snapshot_id=s.snapshot["snapshot_id"], camera="agentview", x=95, y=170
            ),
        )["status"]
        == "read"
    )
    require(s.actor("first", "move", moves[0])["status"] == "motion_completed")
    require(s.actor("sample", "observe", {})["status"] == "read")
    r = s.actor("second", "move", moves[1])
    require(
        r["status"] == "partial" and r["permission"] == "new_check" and not s.readonly
    )
    before = np.linalg.norm(r["target_minus_actual_world_m"])
    t = s.actor("new", "move", moves[1])
    require(t["status"] in ("partial", "motion_completed") and t["actual_steps"] > 0)
    require(
        t["execution"] != r["execution"]
        and np.linalg.norm(t["target_minus_actual_world_m"]) < before
    )
    from r01_a11_score import evidence

    evidence(s.arm.run / "evaluation", t["steps"], s.prefix46)
