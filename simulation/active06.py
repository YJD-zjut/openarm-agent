"""Isolated epistemic decisions. Sensor crop applies only to public output."""
import base64, json, time, random, subprocess, fcntl
from pathlib import Path
from io import BytesIO
from PIL import Image
import numpy as np
from backend import Sim, HERE, put
from agent import local
from formal05 import Transfer, run

ROOT = HERE / "runs" / "desktop06"
HOME = [
    1.1462480305225617,
    0.5809201409492323,
    -1.2974001265169504,
    1.4237292512086301,
    1.1415698629835995,
    0.77055044927799,
    -1.50182505520161,
]
LAYOUT = [
    (0.002, -0.121, 0.04, 265, 0),
    (-0.003, -0.123, -0.07, 0, 575),
    (0.004, -0.118, 0.09, 258, 0),
    (-0.002, -0.117, 0.025, 0, 0),
]
FIX = [-0.048, 0.052, 0.0]
SYS = "右腕D435固定在右手，空爪。桌上只有一枚方块，红色或蓝色，任务是决定是否选择它作为红色目标。只有所给腕部传感器可用。黑色屏蔽部分无数据，屏蔽固定在图像上。Base单位m，光学坐标右、下、前。"
ASK = "根据当前证据，只输出JSON对象，state取red/blue/unknown，confidence为0至1，decision取select/reject/defer，reason简短。"
FIRST = " 可额外进行一次观察，也可停止。再加字段action取stop/repeat/move，若move加delta为Base相对平移三元数组，长度不超过0.075m，z分量非负，姿态固定。另加prediction简述需要区分什么及预计看到什么。"


def init(i):
    u, v, yaw, _, _ = LAYOUT[i // 2]
    color = ["red", "blue"][(i % 2) ^ ((i // 2) % 2)]
    s = Sim(dict(objects=[[u, v, yaw, color]], seed=6600 + i, window04=True))
    s.move(np.array(HOME), 0.044, "common_view")
    return s


def view(s, i, folder, label):
    start = time.perf_counter()
    snap = s.get_robot_snapshot()
    im, z, T = s.frames["d435"]
    h, w = LAYOUT[i // 2][-2:]
    rgb = im.copy()
    rgb[:h] = 0
    rgb[:, :w] = 0
    buf = BytesIO()
    Image.fromarray(rgb).save(buf, format="PNG")
    (folder / (label + ".png")).write_bytes(buf.getvalue())
    meta = dict(
        time_s=snap["sim_time"],
        T_base_optical=T.round(5).tolist(),
        masked_top_rows=h,
        masked_left_cols=w,
    )
    msg = [
        dict(type="text", text=json.dumps(meta)),
        dict(
            type="image_url",
            image_url=dict(
                url="data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()
            ),
        ),
    ]
    put(
        folder / (label + ".json"),
        dict(time_s=time.perf_counter() - start, snapshot=snap["snapshot_id"]),
    )
    return msg


def question(parts, q):
    return dict(role="user", content=parts + [dict(type="text", text=q)])


def ask(folder, name, hist):
    p = dict(
        model="qwen4",
        messages=hist,
        temperature=0,
        reasoning_effort="low",
        max_tokens=1024,
    )
    put(folder / (name + ".request.json"), p)
    t = time.perf_counter()
    try:
        r = local(p)
    except Exception as e:
        r = dict(error=str(e))
    put(folder / (name + ".response.json"), r)
    put(folder / (name + ".time.json"), dict(seconds=time.perf_counter() - t))
    msg = r.get("choices", [{}])[0].get("message", dict(role="assistant", content=""))
    text = (msg.get("content") or "").strip()
    try:
        if text.startswith("```json") and text.endswith("```"):
            text = text[7:-3]
        a = json.loads(text)
    except ValueError:
        a = None
    return msg, a if isinstance(a, dict) else {}


def perform(s, a):
    if a.get("action") in ("repeat", "stop"):
        return a["action"]
    d = a.get("delta")
    if (
        a.get("action") != "move"
        or not isinstance(d, list)
        or len(d) != 3
        or not all(type(x) in [int, float] and np.isfinite(x) for x in d)
        or not 0 < np.linalg.norm(d) <= 0.075
        or d[2] < 0
    ):
        return "invalid"
    args = dict(
        action="move_relative",
        frame="base",
        translation_m=d,
        rotation_vector_rad=[0, 0, 0],
        assessment=dict(holding_state="empty", reason="observation"),
    )
    try:
        s.check_motion(**args)
        return s.dispatch("execute_robot_action", **args)["status"]
    except ValueError as e:
        return str(e)[:80]


def episode(i):
    dest = ROOT / f"f{i}"
    dest.mkdir()
    hist = [dict(role="system", content=SYS)]
    first = init(i)
    put(dest / "initial.json", dict(run=first.run.name))
    try:
        initial = view(first, i, dest, "pre")
        q = question(initial, ASK + FIRST)
        msg, a = ask(dest, "pre", hist + [q])
        ref = first.d.qpos.copy()
    finally:
        first.close()
    for k in random.Random(i + 804).sample(["repeat", "fixed", "chosen"], 3):
        sub = dest / k
        sub.mkdir()
        s = init(i)
        try:
            assert np.array_equal(ref, s.d.qpos)
            start_sim = float(s.d.time)
            t = time.perf_counter()
            arg = {
                "repeat": dict(action="repeat"),
                "fixed": dict(action="move", delta=FIX),
                "chosen": a,
            }[k]
            status = perform(s, arg)
            put(
                sub / "branch.json",
                dict(
                    run=s.run.name,
                    status=status,
                    args=arg,
                    action_s=time.perf_counter() - t,
                    sim_s=float(s.d.time) - start_sim,
                ),
            )
            if status not in ("repeat", "completed"):
                continue
            after = view(s, i, sub, "post")
            suffix = question(
                [
                    dict(
                        type="text",
                        text="本次实际观测操作（可能与提议不同）"
                        + json.dumps(
                            dict(
                                action=arg.get("action"),
                                delta=arg.get("delta"),
                                status=status,
                            )
                        ),
                    )
                ]
                + after,
                ASK,
            )
            contexts = {"full": hist + [q, msg, suffix], "current": hist + [suffix]}
            # Same last user message. No public strategy or outcome labels.
            for mode in random.Random(500 + i).sample(list(contexts), 2):
                if mode == "full" or k == "fixed":
                    ask(sub, mode, contexts[mode])
        finally:
            s.close()
    (dest / "done").touch()


class Task(Transfer):
    def started(self, sim):
        put(self.slot / "run.json", dict(run=sim.run.name))


if __name__ == "__main__":
    ROOT.mkdir(exist_ok=True)
    lock = (ROOT / "lock").open("a")
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    if not (ROOT / "version.json").exists():
        put(
            ROOT / "version.json",
            dict(
                commit=subprocess.check_output(
                    ["git", "rev-parse", "HEAD"], text=True
                ).strip()
            ),
        )
    assert (
        json.loads((ROOT / "version.json").read_text())["commit"]
        == subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    )
    for i in [0, 3, 6, 5, 2, 7, 1, 4]:
        if not (ROOT / f"f{i}").exists():
            print("pair", i, flush=True)
            episode(i)
    for i, args in enumerate(
        [
            ("P4", "heldout", 3601, 14),
            ("F2", "transfer", 3602, 12),
            ("B2", "multi", 3603, 10),
            ("B2", "S07", 3604, 10),
            ("F2", "transfer", 3605, 12),
        ]
    ):
        task = Task(*args)
        task.slot = ROOT / f"n{i}"
        if task.slot.exists():
            continue
        task.slot.mkdir()
        run("transfer" + str(i), experiment=task)
