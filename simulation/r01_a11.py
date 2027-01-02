"""Isolated A1.1. Run from simulation only after case-specific clearance."""
import json, sys, time, shutil, subprocess, urllib.request
from contextlib import nullcontext
from r01_v2_count import token_batch
from pathlib import Path
import numpy as np
from bridge11 import MetricView
from r01_first import First, Session
from r01_short import tools, tool, view, CAMS
from r01_api import pose
from r01_a11_guard import TOTAL, EXT, reserve, precheck
from r01_v2_agent import send_http, remaining, sha, compact, count, usage

ROOT = Path("../../R01")
TASK = {
    "K1": "Pick up the tall orange-red bottle with the light gray cap and keep holding it.",
    "01": "Pick up the BBQ sauce bottle and keep holding it.",
    "02": "Pick up the ketchup bottle and keep holding it.",
}
TOOLS = tools + [
    tool(
        "surface_point",
        "Visible surface point, NOT grasp center. Current snapshot only. Integer pixels from top left (x right, y down), 384x384. Axial depth m, world point and TCP offsets in metres. Neighbourhood may mix surfaces.",
        dict(
            snapshot_id=dict(type="string"),
            camera=dict(type="string", enum=list(CAMS)),
            x=dict(type="integer", minimum=0, maximum=383),
            y=dict(type="integer", minimum=0, maximum=383),
        ),
        ["snapshot_id", "camera", "x", "y"],
    )
]
PROMPT = """Panda simulation. Return one tool call or finish in plain text reporting your judgment, evidence and any uncertainty. Never invent feedback. At most 20 responses including final. Motion invalidates snapshot; observe samples both cameras without advancing simulation. Body eef is grip site in world m, quat xyzw is tool body orientation (not site rotation), local Y is jaw opening axis, gap_m measured. Absolute top-down yaw 0 aligns tool X with world X. Segment completion and contact checks do not establish identity or success. Loaded motion requires current opposed contact evidence; opening with load requires verified support. After final report the evaluator may independently advance 0.25 s with unchanged jaw target and zero OSC increments. No automatic corrective action."""


def point(s, a):
    if not isinstance(a, dict) or set(a) != {"snapshot_id", "camera", "x", "y"}:
        raise ValueError("arguments")
    sn = s.snapshot
    if (
        not sn
        or sn["state_id"] != s.current()["id"]
        or sn["snapshot_id"] != a["snapshot_id"]
    ):
        raise ValueError("stale_snapshot")
    c, x, y = a["camera"], a["x"], a["y"]
    if c not in CAMS or not all(type(i) is int and 0 <= i < 384 for i in (x, y)):
        raise ValueError("camera_or_pixel")
    d = s.arm.data
    k, t, z = [d[c + i] for i in ("_K", "_T", "_z")]
    if (
        z.shape != (384, 384)
        or not np.isfinite(k).all()
        or not np.isfinite(t).all()
        or min(k[0, 0], k[1, 1]) <= 0
    ):
        raise RuntimeError("invalid calibration")
    v = MetricView(
        d[c],
        z,
        t,
        dict(fx=k[0, 0], fy=k[1, 1], ppx=k[0, 2] + 0.5, ppy=k[1, 2] + 0.5),
        sn["snapshot_id"],
        c,
        "libero",
        "world",
    )
    p = v.xyz[y, x]
    if not v.valid[y, x] or not np.isfinite(p).all() or z[y, x] <= 0:
        raise ValueError("invalid depth")
    sl = np.s_[max(y - 1, 0) : y + 2, max(x - 1, 0) : x + 2]
    valid = z[sl][v.valid[sl] & np.isfinite(z[sl]) & (z[sl] > 0)]
    delta = p - np.array(sn["eef"])
    return dict(
        status="read",
        query=a,
        **(dict(state_id=sn["state_id"],measured_sim_s=s.current()["time"],
            types=dict(world_m="world point m; move world absolute reference, not a grasp center",
                       world_delta_m=("world vector m from snapshot TCP to visible surface; frame=world_delta adds xyz_m to current TCP. Recompute after motion."
                                      if getattr(s, "supports_world_delta", False) is True
                                      else "world vector m; no direct move mode"),
                       tcp_delta_m="local vector m from grip_site in body axes at this snapshot; current_tcp only at same state or snapshot_tcp with this snapshot_id")) if s.window46 else {}),
        axial_m=float(z[y, x]),
        world_m=p.tolist(),
        world_delta_m=delta.tolist(),
        tcp_delta_m=pose(sn["quat"]).inv().apply(delta).tolist(),
        valid_3x3=len(valid),
        edge_or_missing=len(valid) != 9,
        depth_span_m=float(np.ptp(valid)),
        quality="surface only; mixed pixels or occlusion possible",
    )


class Local(Session):
    _extending = False

    def current(self):
        x = super().current()
        return dict(
            x,
            remaining_actor_steps=None if self.actor_limit is None else max(0, self.actor_limit - x["steps"]),
            contact_checks=json.loads(str(self.arm.data["contact_facts"])),
        )

    def __init__(self, arm, kind):
        self.actor_limit = 172 if kind=="S4" else TOTAL["01" if kind=="S5" else kind] - EXT
        if getattr(self, "continuous_steps", False):
            from r03re_window import check_worker
            check_worker(arm)
            self.actor_limit = None
        super().__init__(
            arm,
            "reference" if kind in ("witness","S4") else "qwen4",
            "deterministic" if kind in ("witness","S4") else "self",
            self.actor_limit,
        )

    def a11_check(self, cmd, n):
        if reserve(cmd) != n:
            raise RuntimeError("reservation")
        precheck(self.current()["contact_checks"], cmd)

    def capture(self):
        r = super().capture()
        for c in CAMS:
            image = self.arm.data[c]
            if (
                image.shape != (384, 384, 3)
                or image.dtype != np.uint8
                or not np.ptp(image)
            ):
                raise RuntimeError("render invalid")
        return r

    def actor(self, cid, name, a):
        if type(cid) != str or not cid or cid in self.seen:
            raise ValueError("invalid tool id")
        if name != "surface_point":
            r = self.call(cid, name, a, self.current()["id"])
            if self.window46 and name=="move" and "resolved" in r:
                r=dict(r,original_move=a,resolved_frame="world point m, orientation xyzw")
            if r["status"] == "not_started":
                r = dict(
                    r, remaining_actor_steps=self.current()["remaining_actor_steps"]
                )
            return r
        self.seen.add(cid)
        if self.unknown:
            raise RuntimeError("unknown")
        ref = self.log.decide(
            self.log.obs,
            self.source,
            dict(call_id=cid, name=name, args=a, state_id=self.current()["id"]),
        )
        try:
            r = point(self, a)
        except ValueError as e:
            r = dict(status="not_started", reason=str(e))
        self.event("metric", decision=ref, result=r)
        return self.feedback(cid, r)

    def extend(self):
        import uuid

        self.source = "deterministic"
        self._extending = True
        self.limit = None if self.actor_limit is None else self.actor_limit + EXT
        try:
            return self.call(uuid.uuid4().hex, "_evaluation", {}, self.current()["id"])
        finally:
            self.readonly = True
            self._extending = False
            self.limit = self.actor_limit


def validate_batch(choice, snapshot, *, spatial=False):
    """Batch only pure point reads tied to the same existing snapshot."""
    calls = choice["message"].get("tool_calls") or []
    if choice["finish_reason"] != "tool_calls" or not calls:
        raise ValueError("incomplete calls")
    parsed = []
    ids = set()
    for call in calls:
        if call.get("type") != "function" or not isinstance(call.get("id"), str) or not call["id"] or call["id"] in ids:
            raise ValueError("invalid call identity")
        ids.add(call["id"])
        fn = call["function"]
        args = json.loads(fn["arguments"])
        if not isinstance(args, dict):
            raise ValueError("invalid arguments")
        parsed.append((call["id"], fn["name"], args))
    reads = {"surface_point", "hand_relation", "detail"} if spatial else {"surface_point"}
    if len(parsed)>1 and any(not (spatial and name=="hand_geometry" and not args) and
            (name not in reads or not snapshot or args.get("snapshot_id") != snapshot["snapshot_id"]) for _,name,args in parsed):
        raise ValueError("unsafe concurrent actions")
    return parsed


def opening(s, task):
    return [
        dict(role="system", content=PROMPT + (" Partial means endpoint missed, execution ended. Previous images are historical after motion. World XYZ is a point; TCP XYZ is a displacement. Never reuse a stale snapshot." if s.window46 else "")),
        dict(role="user", content=task),
        view(s),
    ]


def trial(s, task, deadline, *, core_request=None, followup_tasks=()):
    """Run the isolated session, optionally presenting new user tasks at terminal replies."""
    followup_tasks = tuple(followup_tasks)
    if any(not isinstance(task, str) or not task.strip() for task in followup_tasks):
        raise ValueError("invalid follow-up task")
    followups = iter(followup_tasks)
    try:
        return _trial_loop(s, opening(s, task), deadline, core_request, followups,
                           slots=getattr(s,"decision_slots",20))
    finally:
        if getattr(s,'stream_enabled',False):
            from rua_r08f.stream import discard
            discard(s)


def _trial_loop(s, messages, deadline, core_request, followups, *, slots=20):
    limit = getattr(s,"trial_tokens",160000)
    spent = 0
    if slots is None:
        from itertools import count as turns_from
        if not getattr(s, "open_simulation", False) or limit is not None or core_request is not None:
            raise ValueError("open loop requires isolated session")
        turns = turns_from(1)
    else:
        if limit is None:
            raise ValueError("missing token limit")
        turns = range(1, slots+1)
    for turn in turns:
        remaining(deadline)
        payload = dict(
            model="qwen4",
            temperature=0,
            reasoning_effort="low",
            max_tokens=4096,
            messages=messages,
            tools=[t for t in getattr(s,"model_tools",TOOLS) if not s.readonly or t["function"]["name"] not in ("move","gripper","maintain_pose")],
        )
        offer = None
        if core_request is not None:
            from r02_core_context import prepare_request
            payload, offer = prepare_request(payload, **core_request)
        reuse = getattr(s, 'reuse_spans', False)
        if reuse and not getattr(s, 'foundation_enabled', False):
            raise ValueError('unbound preflight batch')
        with token_batch() if reuse else nullcontext() as stats:
            if hasattr(s,"prepare_context"):payload=s.prepare_context(payload,spent)
            wire = compact(payload)
            if getattr(s,'stream_enabled',False):
                if not getattr(s,'foundation_enabled',False):
                    raise ValueError('unbound stream')
                wire['stream']=True
            raw = json.dumps(wire).encode()
            (s.arm.run / f"{turn}.wire").write_bytes(raw)
            if offer is not None:
                from r02_core_context import bind_request
                s.event("core_offer", turn=turn, **bind_request(raw, offer))
            audit = {}
            if getattr(s,"g2",False):
                n=count(wire,audit,output_limit=wire["max_tokens"],adaptive=True,engine_window=getattr(s,"engine_window",False))
            else:
                n = count(wire, audit)
        if stats is not None:
            audit['span_batch'] = stats
        s.event("preflight", turn=turn, wire=sha(raw), spent=spent, **audit)
        if not 0 < n <= 32768 - wire["max_tokens"] or (limit is not None and spent + n + 4096 > limit):
            raise RuntimeError("token reservation")
        try:
            if getattr(s,'stream_enabled',False):
                from rua_r08f.stream import send
                status,b=send(s,turn,raw,remaining(deadline),**getattr(s,'request_limits',{}))
            else:
                status, b = send_http(raw, remaining(deadline),**getattr(s,'request_limits',{}))
        except OSError as exc:
            s.event("delivery_unknown",turn=turn,wire=sha(raw),error=type(exc).__name__)
            raise
        (s.arm.run / f"{turn}.response").write_bytes(b)
        out = json.loads(b)
        s.delivery(wire, out)
        if hasattr(s,"text_call") and out.get("error"):
            s.event("server_error",turn=turn,status=status,error=out["error"],usage=out.get("usage"))
            raise RuntimeError("server error, no retry")
        spent += usage(n, out, output_limit=wire["max_tokens"])
        if out['usage']['completion_tokens']>wire['max_tokens']:raise ValueError('output exceeds available context')
        s.event("charge", turn=turn, spent=spent, status=status)
        remaining(deadline)
        if status != 200 or out.get("error") or out.get("model") != "qwen4":
            raise ValueError("response")
        (choice,) = out["choices"]
        m = choice["message"]
        if m["role"] != "assistant":
            raise ValueError("role")
        calls = m.get("tool_calls") or []
        if not calls:
            if (
                choice["finish_reason"] != "stop"
                or not isinstance(m.get("content"), str)
                or not m["content"].strip()
            ):
                raise ValueError("missing final")
            if hasattr(s,"text_call") and s.text_call(m["content"]):
                s.event("text_not_dispatched",turn=turn)
                messages.extend([m,dict(role="user",content="Text resembling a tool was not dispatched. Use native calls or report in plain text.")])
                continue
            s.event("answer", turn=turn, text=m["content"])
            followup = next(followups, None)
            if followup is None:
                return m["content"]
            if hasattr(s, "defer_physical_followup") and s.defer_physical_followup(turn, followup):
                return m["content"]
            s.event("research_followup", after_turn=turn, task=followup,
                    state_id=s.current()["id"])
            messages.extend([m, dict(role="user", content=followup)])
            continue
        parsed = getattr(s,"parse_calls",validate_batch)(choice, s.snapshot, spatial=getattr(s,"spatial_reads",False))
        images = []
        messages.append(m)
        for cid, name, a in parsed:
            if name in ("move", "gripper", "observe") and s.arm.wait_seconds >= remaining(deadline):
                raise TimeoutError("worker reservation")
            if getattr(s,'foundation_enabled',False):
                from rua_r08f.runtime import invoke
                r=invoke(s,cid,name,a)
            else:
                r = s.actor(cid, name, a)
            if s.window46 and r["status"] == "partial":
                r.update(requests_left=None if slots is None else slots-turn,
                         tokens_left=None if limit is None else limit-spent,
                         seconds_left=None if slots is None else remaining(deadline),
                         protection=("See measured body and component receipts. Partial does not certify an empty hand or absence of contact."
                                     if getattr(s,"scoped_partial",False) else "empty, no robot contact recorded; prior execution ended"),
                         choices="read or finish only: transfer unconfirmed" if s.readonly else "read, finish or propose fresh action subject to independent checks")
            elif hasattr(s,"isolate") and (s.unknown or r["status"] in ("interrupted","unknown")):
                r=s.isolate(r)
            elif r["status"] not in ("read", "motion_completed", "not_started") or s.unknown:
                raise RuntimeError(r)
            messages.append(dict(role="tool", tool_call_id=cid, content=json.dumps(r)))
            if name == "observe" and r["status"] == "read":
                (images if getattr(s,"defer_refresh_image",False) else messages).append(view(s))
            if getattr(s,"program_frames",None):
                images.extend(s.program_frames)
                s.program_frames.clear()
            if getattr(s,"extra",None):
                images.append(s.extra)
                s.extra=None
        if getattr(s,'stream_enabled',False):
            from rua_r08f.stream import discard
            discard(s)
        messages.extend(images)
    if getattr(s,"terminal_report",False) and not s.unknown and not s.log.inflight and not core_request:
        return s.closeout(messages,spent,deadline)
    raise RuntimeError("no final within budget")


def reference(s, kind="witness"):
    filename, digest = {
        "witness": ("3302-1.json", "9dcc7c2b49301129239a4b0c65341d4f7ba5d5433c9158b77500121b0f10b964"),
        "K1W": ("3302-0.json", "a9cd84f03f04de3ecfacc01bd6efbb24f21a92ac2a12234b9bf751ff29c8c9e2"),
    }[kind]
    raw = (ROOT / "audit2" / filename).read_bytes()
    if sha(raw) != digest:
        raise ValueError("reference")
    for i, c in enumerate(CAMS):
        result = s.actor(
            "q" + str(i),
            "surface_point",
            dict(snapshot_id=s.snapshot["snapshot_id"], camera=c, x=192, y=192),
        )
        if result["status"] != "read":
            raise RuntimeError(result)
    for i, (wire, _) in enumerate(json.loads(raw)["results"][:4]):
        args = json.loads(wire)
        r = s.actor(str(i), "gripper" if "command" in args else "move", args)
        if r["status"] != "motion_completed":
            raise RuntimeError(r)
        if s.actor("obs" + str(i), "observe", {})["status"] != "read":
            raise RuntimeError("sample")


def pins():
    checks = ROOT / "a1local/backend.sha256"
    if (
        sha(checks.read_bytes())
        != "adfbea55f1f61359e4bead26f6b140ae52cba343c024e2ed124a8d8a82d93664"
    ):
        raise RuntimeError("backend manifest")
    for line in checks.read_text().splitlines():
        h, name = line.split()
        if (
            sha(
                (
                    Path("../../v10/benchmark/lib/python3.10/site-packages") / name
                ).read_bytes()
            )
            != h
        ):
            raise RuntimeError(name)
    start = ROOT / "first"
    file = start / "inputs.json"
    if (
        sha(file.read_bytes())
        != "47711b5a67f080c72d409604d27f01444022264f565505ace4ac21b3e3ab2165"
    ):
        raise RuntimeError("inputs")
    for path, h in json.loads(file.read_text()).items():
        if sha(Path(path).read_bytes()) != h:
            raise RuntimeError(path)
    p = start / "start.json"
    if (
        sha(p.read_bytes())
        != "a55b1813bdde39d6c371bedcb8e464a5443ecab225c5b6820049878a24b0a5d2"
    ):
        raise RuntimeError("start")
    return json.loads(p.read_bytes())


def main(kind):
    from r01_a11_score import evaluate

    start = pins()
    # Reuse the existing transport profiles, never the case identity or score.
    profile = {"K1W": "witness", "K1": "S5"}.get(kind, kind)
    newer=profile in ("S4","S5")
    cap = {"S4":172,"S5":375}[profile] if newer else TOTAL[profile]
    if shutil.disk_usage(".").free < 16 * 2 ** 30:
        raise RuntimeError("disk")
    gpu = subprocess.check_output(
        ["nvidia-smi", "--query-gpu=name,memory.free", "--format=csv"]
    ).decode()
    model = None
    if profile not in ("witness","S4"):
        model = json.load(
            urllib.request.urlopen("http://127.0.0.1:11439/v1/models", timeout=5)
        )
        if not any(
            x["id"] == "qwen4"
            and x["status"]["value"] == "loaded"
            and x["meta"]["n_ctx"] == 32768
            for x in model["data"]
        ):
            raise RuntimeError("model identity")
    marker = ROOT / ("a11-attempt-" + kind)
    with marker.open("x") as f:
        print(
            json.dumps(dict(gpu=gpu, model=model, start=time.time(), cap=cap)), file=f
        )
    deadline = time.monotonic() + 900

    class Body(First):
        window46=newer
        worker_flags = (f"--d046-{cap}" if newer else f"--r01-a11-{cap}",)

    arm = Body(dict(fixture14=3302, initial=0))
    try:
        with marker.open("a") as f:
            print(arm.run, file=f)
        s = Local(arm, profile)
        try:
            if s.current()["locked"] or any(
                arm.data[k].tolist() != v for k, v in start.items()
            ):
                raise RuntimeError("start mismatch")
            if kind=="S4":
                from r01_d046 import witness
                witness(s)
                return
            if profile == "witness":
                reference(s, kind)
            else:
                trial(s, TASK["01" if kind=="S5" else kind], deadline)
            remaining(deadline)
            evaluate(s, kind, deadline)
            remaining(deadline)
        except Exception as e:
            s.event("stopped", reason=repr(e))
            raise
        finally:
            s.close()
    finally:
        arm.close()


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] != "--independently-cleared":
        raise SystemExit("case-specific clearance required")
    main(sys.argv[2])
