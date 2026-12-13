"""Counterfactual selection using only the chosen physical sample from V0.7."""
import random
from adapt08 import (
    A,
    ROOT,
    HERE,
    put,
    json,
    np,
    now,
    predict,
    feedback,
    sensor,
    estimate,
)
from agent import local

BANK = HERE / "runs" / "desktop07" / "mapping"
CONDITIONS = {
    "normal": (0, 0),
    "transient": (20, 0),
    "offset": (20, 20),
    "negative": (-15, -15),
}
OPTIONS = ["fixed", "random", "info", "agent"]
PROMPT = """你负责相机预测校准。每项是不同方向的可执行平移，预测为静止特征的像素位移。可能无偏差、偶然单次误差或持续光轴滚转误差。首条来自例行操作。可再采至多3条，代价相同。可请求按所选记录拟合一个滚转修正并结束，或保留原模型直接结束。目标是新场景平均像素误差不超过5且少做额外交互。仅返回JSON对象，action为probe/fit/keep，probe时index为一个尚未采样的动作编号，fit时use为用于拟合的记录编号数组，reason给出简短依据。"""


def load(i):
    return json.loads((BANK / f"t{i}" / "result.json").read_text())


def sample(j, fault):
    r = load(j)
    pre = sensor(r["pre"], fault)
    return dict(index=j, **feedback(pre, r["post"], predict(pre, A[j], 0.0)))


def request(hist, folder, j):
    p = dict(
        model="qwen4",
        messages=hist,
        temperature=0,
        reasoning_effort="low",
        max_tokens=1024,
    )
    put(folder / f"{j}.request.json", p)
    t = now()
    try:
        r = local(p)
    except Exception as e:
        r = {"error": str(e)}
    sec = now() - t
    put(folder / f"{j}.response.json", r)
    m = r.get("choices", [{}])[0].get("message", {})
    a = (m.get("content") or "").strip()
    try:
        x = json.loads(a[7:-3] if a.startswith("```json") and a.endswith("```") else a)
        if not isinstance(x, dict):
            x = {}
    except ValueError:
        x = {}
    return x, sec, r.get("usage") or {}


def policy(name, case, seed, base):
    f = base / f"{case}-{name}-{seed}"
    f.mkdir()
    start = now()
    first, stable = CONDITIONS[case]
    # Nominal menu uses the current calibration, not a measured answer.
    obs = sensor(load(0)["pre"], stable)
    menu = {j: predict(obs, d, 0)["predicted"] for j, d in enumerate(A)}
    samples = [sample(0, first)]
    calls = []
    used = []
    b = 0.0
    status = "budget"
    rand = random.Random(seed)
    for step in range(4):
        seen = {x["index"]: x for x in samples}
        left = [j for j in menu if j not in seen]
        if name == "agent":
            history = [
                dict(role="system", content=PROMPT),
                dict(
                    role="user",
                    content=json.dumps(
                        dict(options=menu, samples=samples, remaining=3 - step),
                        ensure_ascii=False,
                    ),
                ),
            ]
            a, t, u = request(history, f, step)
            calls.append(dict(seconds=t, usage=u, answer=a))
        elif name == "info":
            votes = [x for x in samples if abs(x["signed_deg"]) >= 8 and x["err"] > 5]
            if samples[-1] not in votes:
                a = dict(action="keep")
            elif len(votes) >= 2 and np.sign(votes[-1]["signed_deg"]) == np.sign(
                votes[-2]["signed_deg"]
            ):
                a = dict(action="fit", use=[x["index"] for x in votes[-2:]])
            else:
                a = dict(
                    action="probe",
                    index=max(left, key=lambda j: np.linalg.norm(menu[j])),
                )
        elif step == 2:
            a = dict(action="fit", use=list(seen))
        else:
            a = dict(
                action="probe",
                index=rand.choice(left) if name == "random" else step + 1,
            )
        action = a.get("action")
        if action == "keep":
            status = "keep"
            break
        if action == "fit":
            ids = a.get("use")
            if (
                isinstance(ids, list)
                and ids
                and all(type(i) == int and i in seen for i in ids)
                and len(set(ids)) == len(ids)
            ):
                b = estimate([seen[i] for i in ids])
                used = ids
                status = "fit"
            else:
                status = "invalid_fit"
            break
        j = a.get("index")
        if action != "probe" or type(j) != int or j not in left or step >= 3:
            status = "invalid_probe"
            break
        samples.append(sample(j, stable))
    put(
        f / "result.json",
        dict(
            samples=samples,
            calls=calls,
            correction=b,
            status=status,
            used=used,
            wall_s=now() - start,
        ),
    )


if __name__ == "__main__":
    d = ROOT / "selection"
    d.mkdir()
    for case in ["transient", "offset", "normal", "negative"]:
        for name in OPTIONS:
            for seed in range(10) if name == "random" else [0]:
                print(case, name, seed, flush=True)
                policy(name, case, seed, d)
