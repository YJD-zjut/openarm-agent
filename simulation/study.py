"""Synchronous, loopback only. No evaluator inputs."""
from agent import *
from copy import deepcopy
from collections import Counter
from time import perf_counter as clock
from r04a_arguments import NotStarted

TASK = "请使用右臂自主抓取桌面上的红色方块，并抬离桌面，确认实际效果后保持。"
SYSTEM = "OpenArm 双臂仿真，仅右臂可用。Base 为基座，TCP 为当前工具坐标，单位米、弧度。TCP +Z 指向指尖，双指沿局部Y开合。滑块单侧读数不等于开口。操作同步返回，后续动作以 after_operation 携带前一次操作编号。快照更新或动作使旧预览失效。操作完成不等于任务成功。"
SCENES = {
    "S01": {},
    "S02": {"objects": [[0.012, -0.128, 0, "red"]]},
    "S03": {"objects": [[0, -0.12, 0.19, "red"]]},
    "S04": {"objects": [[0.07, 0.055, 0.1, "blue"], [0, -0.12, 0, "red"]]},
    "S05": {"mask": [490, 518]},
    "S06": {"initial_budget": 1},
    "S07": {"objects": [[0, -0.12, 0, "blue"]]},
    "S08": {},
    "S09": {"zone": [0.30, -0.09]},
    "edge": {"objects": [[0, -0.21, 0, "red"]]},
    "drop": {"drop": 0.85},
}
MATRIX = "S01C S08A S09D S02D S03D S01B S01D S01E S01F S06F S06C S04D S07D S05D".split()


def declarations(group):
    out = deepcopy(tools)
    if group == "A":
        out = [t for t in out if "grasp" not in t["function"]["name"]]
    else:
        out[3] = spec(
            "prepare_grasp_preview",
            "当前快照中兼容红方块的有限候选搜索。budget 1至64，默认64，yaw_start 首个方向角度，按90度递减。新搜索替换旧预览。",
            dict(
                budget=dict(type="integer", minimum=1, maximum=64),
                yaw_start=dict(type="integer", enum=[0, 90, 180, -90]),
            ),
        )
        out.append(
            spec(
                "place_on_support",
                "已持有兼容方块、近桌面法线姿态及新观测时，将负载运至桌面Base XY，受保护下放、释放并撤离。",
                dict(
                    x_m=dict(type="number"),
                    y_m=dict(type="number"),
                    after_operation=number,
                    snapshot_id=s,
                ),
                ["x_m", "y_m", "after_operation", "snapshot_id"],
            )
        )
    if group == "B":
        out = [
            t
            for t in out
            if t["function"]["name"] not in ("check_motion", "execute_robot_action")
        ]
    return out


def evidence(sim, prev):
    curr = sim.inspect_scene()
    view = {}
    for n, (im, z, T) in sim.frames.items():
        r, g, b = im.astype(float).transpose(2, 0, 1)
        mask = (r > 45) & (r > 1.8 * g) & (r > 1.8 * b)
        view[n] = dict(
            red_pixels=int(mask.sum()),
            valid_red_depth=int((mask & (z > 0)).sum()),
            estimate=curr[n],
        )
    out = dict(
        snapshot=sim.snap,
        after_operation=len(sim.ops),
        views=view,
        holding="not established by slide or color alone",
    )
    if prev:
        out.update(
            previous=prev["snapshot"],
            tcp_change_m=(fk(sim.d)[:3, 3] - prev["tcp"]).tolist(),
        )
        for n, item in curr.items():
            old = prev["views"][n]["estimate"]
            if item and old:
                view[n]["apparent_top_delta_m"] = (
                    np.array(item["top"]) - old["top"]
                ).tolist()
    return dict(**out, tcp=fk(sim.d)[:3, 3].tolist())


def perform(sim, n, a, group, events):
    aeg = group in "DE"
    if n == "prepare_grasp_preview":
        start = clock()
        idx = len(sim.candidates)
        budget = a.get("budget", 64)
        if not events["search"]:
            budget = min(budget, sim.cfg.get("initial_budget", 64))
        try:
            result = sim.prepare_grasp_preview(budget, a.get("yaw_start", 90))
        except ValueError as e:
            result = {"error": str(e)}
        tested = sim.candidates[idx:]
        causes = Counter(
            "path_collision"
            if isinstance(t["rejected"], list)
            else "bounded_ik_no_solution"
            for t in tested
            if t["rejected"]
        )
        info = dict(
            snapshot=sim.snap,
            budget=budget,
            total=64,
            checked=len(tested),
            remaining=64 - len(tested),
            elapsed_s=clock() - start,
            failures=causes,
            scope="four orientations, up to 16 starts each; local search",
            error=result.get("error"),
        )
        events["search"].append(info)
        result.pop("attempts", None)
        if group in "DF":
            result["coverage"] = info
        return result
    result = invoke(sim, n, a)
    if n == "get_robot_snapshot":
        ev = evidence(
            sim, events["observations"][-1] if events["observations"] else None
        )
        events["observations"].append(ev)
        if aeg:
            result["observed_evidence"] = ev
    if "attempt_id" in result:
        keys = "operation_number attempt_id status reason halted partial refresh_required gripper_outcome".split()
        if n == "place_on_support" and result.get("reason") == "bounded_transport_search_failed":
            keys.append("transport_search")
        if aeg:
            keys += " observation_before intent actual_base actual_delta error goal_tcp stages body".split()
        return {k: result[k] for k in keys if k in result}
    return result


def run(key, seed=31, model=local, effort="low", limit=4096, experiment=None,
        *, followup_tasks=()):
    # Match r01_a11.trial: user messages after autonomous answers only.
    # No scoring, automatic release, new physical permission or implicit action.
    if not isinstance(followup_tasks, (list, tuple)) or any(
        not isinstance(t, str) or not t.strip() for t in followup_tasks
    ):
        raise ValueError("expected nonempty followup strings")
    if followup_tasks and not getattr(experiment, "open_cognition", False):
        raise ValueError("followups require the open simulation profile")
    followup_tasks = tuple(followup_tasks)
    followups = iter(followup_tasks)
    start = clock()
    scene, group = key[:-1], key[-1]
    if experiment:
        scene, group = "S01", "C"
    assert group in list("ABCDEF")
    cfg = dict(SCENES[scene], seed=seed, search_seed=3, case=key)
    api = declarations(group)
    task = (
        TASK
        if scene != "S09"
        else "请用右臂自主抓取桌面上的红色方块，抬离桌面后放到Base平面坐标(0.30,-0.09)米为中心、半径0.015米的桌面区域，释放并撤离，确认结果。"
    )
    budget = 12
    if experiment:
        cfg, api, task, budget = experiment.setup()
    sim = getattr(experiment, "sim_class", Sim)(cfg)
    print(key, sim.run.name, flush=True)
    if hasattr(experiment, "started"):
        experiment.started(sim)
    hist = [
        dict(role="system", content=getattr(experiment, "system", SYSTEM)),
        dict(role="user", content=task),
    ]
    ev = dict(
        requests=[],
        calls=[],
        observations=[],
        search=[],
        termination="budget",
        started=time.time(),
        setup_s=clock() - start,
    )
    native = None
    try:
        if experiment:
            hist = experiment.begin(sim, hist, ev)
            ev.update(started=time.time(), setup_s=clock() - start)
        opened = getattr(experiment, "open_cognition", False)
        if opened != (budget is None) or opened and limit is not None:
            raise ValueError("inconsistent open cognition configuration")
        if followup_tasks:
            from rua_r05m.session_binding import fingerprint
            put(sim.run / "instructions.json", dict(run_id=sim.run.name,
                config_sha256=fingerprint(cfg), user_sha256=[
                    fingerprint(t) for t in (task, *followup_tasks)]))
        if hasattr(experiment, 'open_native'):
            native = experiment.open_native(sim, model, ev)
        from itertools import count
        for i in (count() if opened else range(budget)):
            if hasattr(experiment, 'tools_for'):
                api = experiment.tools_for(sim, api)
            data = dict(
                model="qwen4",
                messages=hist,
                tools=api,
                temperature=0,
                reasoning_effort=effort,
                max_tokens=limit,
            )
            if opened:
                data.pop("max_tokens")
                data["profile"] = experiment.profile
            if (opened and getattr(experiment, "snapshot_context", False)
                    and any(t.get("function", {}).get("name") == "review_snapshot" for t in api)):
                from rua_r05.snapshot_context import project
                data["messages"] = project(hist)
            if native is not None:
                i = len(ev["requests"])  # Includes independent in-motion requests
                data = native.prepare(i, data, hist)
            put(sim.run / f"{i}.request.json", data)
            t = clock()
            try:
                out = model(data) if native is None else native.infer(i, data)
            except Exception as error:
                if not opened:
                    raise
                ev["requests"].append(dict(s=clock()-t, delivered=None, response_received=False, error=type(error).__name__))
                ev["termination"] = "delivery_unknown"
                break
            ev["requests"].append(dict(s=clock() - t, usage=out.get("usage") if isinstance(out,dict) else None))
            put(sim.run / f"{i}.response.json", out)
            if opened:
                failure = experiment.failure(out)
                if failure:
                    if (failure == "format_error" and native is not None
                            and native.rejected_output(i, out, hist)):
                        continue  # New actor decision. No parsed call or action was attempted.
                    ev["termination"] = failure
                    break
            if "error" in out:
                ev["termination"] = "api_error"
                break
            choice = out["choices"][0]
            msg = choice["message"]
            hist.append(msg)
            if native is not None:
                native.accept(i, msg)
            if not msg.get("tool_calls"):
                if followup_tasks:
                    if sim.locked:
                        ev["termination"] = "safety_stop"
                        break
                    if (choice.get("finish_reason") != "stop" or msg.get("role") != "assistant"
                            or not isinstance(msg.get("content"), str) or not msg["content"].strip()
                            or msg.get("tool_calls") not in (None, []) or msg.get("function_call")):
                        ev["termination"] = "invalid_final"
                        break
                    task = next(followups, None)
                    if task is not None:
                        boundary = dict(after_turn=i, task=task, sim_s=float(sim.d.time),
                                        run_id=sim.run.name, operation_number=len(sim.ops))
                        ev.setdefault("research_followups", []).append(boundary)
                        put(sim.run / f"{i}.followup.json", boundary)
                        hist.append(dict(role="user", content=task))
                        continue
                ev["termination"] = choice["finish_reason"]
                break
            images = []
            for call in msg["tool_calls"]:
                f = call["function"]
                n = f["name"]
                t = clock()
                valid = False
                try:
                    a = json.loads(f["arguments"])
                    if hasattr(experiment, 'validate_arguments'):
                        experiment.validate_arguments(sim, n, a, api)
                    json.dumps(a, allow_nan=False)
                    validate(
                        a,
                        next(
                            d["function"]["parameters"]
                            for d in api
                            if d["function"]["name"] == n
                        ),
                    )
                    valid = True
                    result = (
                        native.invoke(i, call["id"], n, a) if native is not None else
                        experiment.call(sim, n, a, ev)
                        if experiment
                        else perform(sim, n, a, group, ev)
                    )
                    if hasattr(experiment, "images_for"):
                        images.extend(experiment.images_for(sim,n,a,result))
                    if n == "get_robot_snapshot" or (getattr(experiment, "bundled_images", False) and result.get("fresh_snapshot")):
                        for name in getattr(experiment, "cameras", ("d415", "d435")):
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
                except NotStarted as e:
                    if not valid:
                        result = e.feedback
                    else:
                        # This type is not proof of non-execution once the handler was entered.
                        result = dict(error=str(e))
                        if opened and n in experiment.writes:
                            ev['termination'] = 'execution_unknown'
                            result['execution_unknown'] = True
                except Exception as e:
                    result = dict(error=str(e)[:220])
                    if not valid and hasattr(experiment, 'validate_arguments'):
                        result.update(status='not_started', dispatched=False,
                                      validation_stage='before_handler')
                    if opened and valid and n in experiment.writes:
                        ev["termination"] = "execution_unknown"
                        result["execution_unknown"] = True
                ev["calls"].append(
                    dict(
                        i=i,
                        id=call["id"],
                        tool=n,
                        s=clock() - t,
                        schema=valid,
                        result=result,
                    )
                )
                if opened and experiment.unknown(result):
                    ev["termination"] = "execution_unknown"
                    break
                if opened and (sim.locked or result.get('halted')):
                    ev["termination"] = "safety_stop"
                    break
                hist.append(
                    dict(
                        role="tool",
                        tool_call_id=call["id"],
                        content=json.dumps(result, ensure_ascii=False),
                    )
                )
                print(
                    n,
                    result.get("error", result.get("reason", result.get("status", ""))),
                    flush=True,
                )
                if native is not None and native.terminal:
                    ev["termination"] = native.terminal
                    break
            if ev["termination"] in ("execution_unknown","safety_stop") or (
                    native is not None and native.terminal):
                break
            if images:
                hist.append(dict(role="user", content=images))
            if sim.locked:
                ev["termination"] = "safety_stop"
                break
    except Exception as e:
        ev.update(termination="exception", exception=str(e))
    finally:
        if native is not None:
            try:
                native.close()
            except Exception as error:
                ev['native_close_error'] = type(error).__name__
        ev.update(wall_s=clock() - start, sim_s=sim.d.time)
        put(sim.run / "history.json", hist)
        put(sim.run / "events.json", ev)
        if cfg.get("window04") and (not getattr(experiment, "open_cognition", False) or ev["termination"] not in ("execution_unknown","safety_stop")):
            from timing04 import follow

            follow(sim)
        sim.close()
    return sim.run


if __name__ == "__main__":
    for k in sys.argv[1:] or MATRIX:
        run(k)
