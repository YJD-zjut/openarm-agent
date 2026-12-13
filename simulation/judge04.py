"""Separate frozen-judgment experiment; no access to window.json or evaluation."""
from trial04 import *
from evidence04 import receipt
from jsonschema import validate
from pathlib import Path

PROMPT = "判断最新观测时右夹爪是否持有红色方块。只根据给出的两次观测与动作回执。只输出JSON对象，字段 state 取 held、not_held、unstable 或 unknown，confidence 为0至1数值，reason 为简短依据。"


def inputs(f, g):
    read = lambda name: json.loads((f / name).read_text())
    rec = read("pair.json")
    op = read("operations.json")[-1]
    for k, o in zip(("before", "after"), rec["observations"]):
        o["T"] = rec[k]["tcp_pose"]["T_base_tcp"]
    pair = detail(*rec["observations"])
    archive = {op["attempt_id"]: body(op, True), rec["after"]["snapshot_id"]: pair}
    ctx = dict(
        before=rec["before"],
        after=rec["after"],
        operation=receipt(op) if g == "B0" else body(op, g == "B1"),
    )
    if g != "B0":
        ctx["evidence"] = pair if g == "B1" else pair["summary"]
    content = [dict(type="text", text=PROMPT + json.dumps(ctx, ensure_ascii=False))]
    for k in ("before", "after"):
        for camera in K:
            img = base64.b64encode(
                (f / (rec[k]["snapshot_id"] + camera + ".png")).read_bytes()
            ).decode()
            content.extend(
                [
                    dict(type="text", text=k + " " + camera),
                    dict(
                        type="image_url",
                        image_url=dict(url="data:image/png;base64," + img),
                    ),
                ]
            )
    return [
        dict(role="system", content=SYSTEM + BODY),
        dict(role="user", content=content),
    ], archive


def judge(f, g, folder):
    folder.mkdir()
    start = clock()
    hist, data = inputs(f, g)
    put(folder / "source.json", dict(run=f.name, group=g))
    ev = dict(requests=[], calls=[], termination="budget")
    try:
        for i in range(3):
            payload = dict(
                model="qwen4",
                temperature=0,
                reasoning_effort="low",
                max_tokens=1024,
                messages=hist,
            )
            if g == "B3":
                payload["tools"] = [query_tool()]
            put(folder / f"{i}.request.json", payload)
            t = clock()
            r = local(payload)
            ev["requests"].append(dict(usage=r.get("usage"), s=clock() - t))
            put(folder / f"{i}.response.json", r)
            if "error" in r:
                ev["termination"] = "api_error"
                break
            m = r["choices"][0]["message"]
            hist.append(m)
            if not m.get("tool_calls"):
                ev["termination"] = r["choices"][0]["finish_reason"]
                break
            for c in m["tool_calls"]:
                t = clock()
                try:
                    if g != "B3" or c["function"]["name"] != "get_action_evidence":
                        raise ValueError("unsupported")
                    a = json.loads(c["function"]["arguments"])
                    validate(a, query_tool()["function"]["parameters"])
                    result = expand(data, a["evidence_id"])
                except (ValueError, KeyError, TypeError) as ex:
                    result = dict(error=str(ex)[:100])
                ev["calls"].append(dict(s=clock() - t, result=result))
                hist.append(
                    dict(
                        role="tool",
                        tool_call_id=c["id"],
                        content=json.dumps(result, ensure_ascii=False),
                    )
                )
    except Exception as exc:
        ev.update(termination="exception", exception=str(exc)[:250])
    finally:
        put(folder / "history.json", hist)
        put(folder / "events.json", dict(**ev, wall_s=clock() - start))
