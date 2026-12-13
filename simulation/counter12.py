"""Frozen last-turn apple counterfactual, no movement or evaluator access."""
from agent import local, put, json, time, Path
from judgment12 import ROOT, summarize


def main():
    (src,) = Path("runs").glob("dd0a2d*/8.request.json")
    dest = Path("runs/decision12")
    dest.mkdir()
    stats = summarize(ROOT / "6")
    for i in (0, 3, 1, 2):
        payload = json.loads(src.read_text())
        if i & 1:
            payload["messages"][0]["content"] += "放置稳定性另要求末一秒物体中心相对终点最大偏移小于2毫米。"
        if i & 2:
            last = payload["messages"][-1]
            result = json.loads(last["content"])
            result["wrist_evidence"] = dict(
                source="d435",
                reference="Base",
                measurement="唯一近球形目标，末一秒中心相对末帧最大位移估计，曲面拟合残差不代表误差上界，身份未独立核实",
                **stats,
            )
            last["content"] = json.dumps(result, ensure_ascii=False)
        put(dest / f"{i}.request.json", payload)
        t = time.perf_counter()
        res = local(payload)
        put(
            dest / f"{i}.response.json",
            dict(time_s=time.perf_counter() - t, response=res),
        )
        print(i, res.get("usage"), flush=True)


if __name__ == "__main__":
    main()
