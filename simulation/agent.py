"""Small local-only trial driver. No arbitrary endpoint or tool dispatch."""
import base64, http.client
from backend import *


def spec(n, desc, p=None, req=()):
    return dict(
        type="function",
        function=dict(
            name=n,
            description=desc,
            parameters=dict(
                type="object",
                properties=p or {},
                additionalProperties=False,
                required=list(req),
            ),
        ),
    )


s = {"type": "string"}
number = {"type": "integer"}
tools = [
    spec("get_robot_snapshot", "取得当前双相机 RGB-D 同步快照、本体与图像，D415 胸部，D435 右腕。"),
    spec("get_robot_state", "读取当前关节、右臂 TCP 与滑块。"),
    spec("inspect_scene", "只读分析当前快照中红色表面、位置和朝向。"),
    spec("prepare_grasp_preview", "当前快照中的兼容红方块，生成并筛查右臂抓取候选，返回 preview_id，不运动。"),
    spec(
        "execute_grasp_attempt",
        "使用有效 preview_id 执行右臂组合抓取能力，含视觉对准、闭爪、抬升与保持。回执只表示动作状态。",
        dict(preview_id=s, after_operation=number),
        ["preview_id"],
    ),
    spec(
        "get_operation_status",
        "按操作编号复读回执。",
        dict(operation_number=number),
        ["operation_number"],
    ),
]
for n, desc in [
    ("execute_robot_action", "右臂相对运动或独立夹爪操作。新操作须带上一操作编号 after_operation。"),
    ("check_motion", "只读检查相对运动 IK 和碰撞。"),
]:
    decl = spec(n, desc)
    p = scope["model_schema"]()
    if n == "execute_robot_action":
        p["properties"]["after_operation"] = number
    decl["function"]["parameters"] = p
    tools.append(decl)


def invoke(sim, n, a):
    if n == "get_robot_snapshot":
        return sim.get_robot_snapshot()
    if n == "get_robot_state":
        return sim.get_robot_state()
    if n == "inspect_scene":
        return sim.inspect_scene()
    if n == "prepare_grasp_preview":
        return sim.prepare_grasp_preview()
    if n == "get_operation_status":
        i = a["operation_number"]
        if i < 1 or i > len(sim.ops):
            raise ValueError("no such operation")
        return sim.ops[i - 1]
    if n == "check_motion":
        return sim.check_motion(**a)
    return sim.dispatch(n, **a)


def local(payload):
    conn = http.client.HTTPConnection("127.0.0.1", 11439, timeout=180)
    try:
        conn.request(
            "POST",
            "/v1/chat/completions",
            json.dumps(payload),
            {"Content-Type": "application/json"},
        )
        return json.load(conn.getresponse())
    finally:
        conn.close()


def trial(task, cfg=None, model=local):
    sim = Sim(cfg)
    print(sim.run, flush=True)
    hist = [
        dict(
            role="system",
            content="OpenArm 双臂仿真，仅右臂可用，工具只作用于当前仿真。Base 为基座，TCP 为当前工具坐标，单位米、弧度。滑块读数不等于开口。操作同步返回，禁止将操作完成等同任务成功。",
        ),
        dict(role="user", content=task),
    ]
    try:
        for i in range(10):
            data = dict(
                model="qwen4",
                messages=hist,
                tools=tools,
                temperature=0,
                reasoning_effort="low",
                max_tokens=4096,
            )
            put(sim.run / f"{i}.request.json", data)
            out = model(data)
            put(sim.run / f"{i}.response.json", out)
            if "error" in out:
                print(out["error"])
                break
            msg = out["choices"][0]["message"]
            hist.append(msg)
            print(i, out.get("usage"), (msg.get("content") or "")[:130], flush=True)
            if not msg.get("tool_calls"):
                break
            images = []
            for call in msg["tool_calls"]:
                f = call["function"]
                n = f["name"]
                try:
                    a = json.loads(f["arguments"])
                    validate(
                        a,
                        next(
                            t["function"]["parameters"]
                            for t in tools
                            if t["function"]["name"] == n
                        ),
                    )
                    result = invoke(sim, n, a)
                    if n == "get_robot_snapshot":
                        for name in ("d415", "d435"):
                            b = base64.b64encode(
                                (sim.run / (sim.snap + name + ".png")).read_bytes()
                            ).decode()
                            images.extend(
                                [
                                    dict(type="text", text=name),
                                    dict(
                                        type="image_url",
                                        image_url=dict(
                                            url="data:image/png;base64," + b
                                        ),
                                    ),
                                ]
                            )
                except Exception as e:
                    result = dict(error=str(e)[:240])
                print(
                    n,
                    str(
                        result.get(
                            "error", result.get("status", result.get("preview_id", ""))
                        )
                    )[:120],
                    flush=True,
                )
                hist.append(
                    dict(
                        role="tool",
                        tool_call_id=call["id"],
                        content=json.dumps(result, ensure_ascii=False),
                    )
                )
            if images:
                hist.append(dict(role="user", content=images))
    finally:
        put(sim.run / "history.json", hist)
        sim.close()


if __name__ == "__main__":
    trial(sys.argv[1] if len(sys.argv) > 1 else "请使用右臂自主抓取桌面上的红色方块，并抬离桌面，确认实际效果后保持。")
