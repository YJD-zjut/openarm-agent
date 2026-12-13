"""Unknown color study: no access to cropped pixels in proposal generation."""
import random
from active06 import init, view, ask, question, perform, Task, run, SYS, ASK
import active06
from learn07 import ROOT, np, args, put, now, F, C, K

LAYOUT = [
    (0.004, -0.125, 0.03, 252, 0),
    (-0.004, -0.122, 0.04, 0, 563),
    (0.001, -0.116, -0.07, 245, 0),
    (-0.003, -0.117, 0.02, 0, 558),
]
D = (
    np.array(
        [
            [0, 0, 50],
            [-60, 0, 0],
            [0, 60, 0],
            [-45, 50, 0],
            [0, 0, 25],
            [-35, 0, 35],
            [0, 35, 35],
        ]
    )
    / 1000
)


def coverage(R, h, w, d):
    # Uniform over hidden image rays. No target or scene coordinates.
    y, x = np.mgrid[4:480:8, 4:640:8]
    keep = (y < h) | (x < w)
    uv = np.stack((x[keep], y[keep]), 1)
    rays = np.c_[(uv - C) / F, np.ones(len(uv))]
    scores = []
    for depth in (0.15, 0.20, 0.25):
        q = rays * depth - R.T @ d
        u, v = (q[:, :2] / q[:, 2:] * F + C).T
        scores.append(np.mean((u >= w) & (u < 640) & (v >= h) & (v < 480)))
    return round(float(np.mean(scores)), 5)


def search():
    active06.LAYOUT = LAYOUT
    dest = ROOT / "search"
    dest.mkdir(parents=True)
    for i in range(8):
        print("search", i, flush=True)
        f = dest / str(i)
        f.mkdir()
        _, _, _, h, w = LAYOUT[i // 2]
        s = init(i)
        try:
            put(f / "initial.json", dict(run=s.run.name))
            pre = view(s, i, f, "pre")
            start = now()
            viable = []
            for j, d in enumerate(D):
                try:
                    s.check_motion(**args(d))
                    viable.append(j)
                except ValueError:
                    pass
            check = now() - start
            start = now()
            R = s.frames["d435"][2][:3, :3]
            score = {j: coverage(R, h, w, D[j]) for j in viable}
            best = max(score, key=score.get)
            put(
                f / "coverage.json",
                dict(score=score, choice=best, compute_s=now() - start, check_s=check),
            )
            ref = s.d.qpos.copy()
        finally:
            s.close()
        for mode in random.Random(i + 200).sample(["plain", "assist"], 2):
            folder = f / mode
            folder.mkdir()
            options = [dict(id=j, delta_m=D[j].tolist()) for j in viable]
            prompt = (
                "选择一项Base平移以观察颜色，姿态不变。候选均已检查可行性。仅输出JSON对象，字段id为整数或-1停止，prediction简述预期。相机参数"
                + str(K["d435"])
                + " 候选"
                + str(options)
            )
            if mode == "assist":
                prompt += " 各id对原遮挡区均匀光线的预计新增覆盖比例（假定深度0.15至0.25m，不保证目标可见）" + str(score)
            msg, a = ask(
                folder,
                "select",
                [dict(role="system", content=SYS), question(pre, prompt)],
            )
            j = a.get("id")
            if type(j) != int or j not in viable:
                put(
                    folder / "branch.json",
                    dict(status="stop" if j == -1 else "invalid"),
                )
                continue
            s = init(i)
            try:
                assert np.array_equal(ref, s.d.qpos)
                t = now()
                status = perform(s, dict(action="move", delta=D[j].tolist()))
                put(
                    folder / "branch.json",
                    dict(run=s.run.name, id=j, status=status, action_s=now() - t),
                )
                if status == "completed":
                    after = view(s, i, folder, "post")
                    ask(
                        folder,
                        "answer",
                        [dict(role="system", content=SYS), question(after, ASK)],
                    )
            finally:
                s.close()
        s = init(i)
        try:
            assert np.array_equal(ref, s.d.qpos)
            t = now()
            status = perform(s, dict(action="move", delta=D[best].tolist()))
            put(
                f / "rule_action.json", dict(run=s.run.name, status=status, action_s=now() - t)
            )
            if status == "completed":
                view(s, i, f, "rule")
        finally:
            s.close()


def regression():
    for i, spec in enumerate(
        [
            ("F2", "transfer", 2502, 12),
            ("P4", "heldout", 7701, 14),
            ("B2", "S07", 7702, 10),
            ("F2", "transfer", 2508, 12),
        ]
    ):
        task = Task(*spec)
        task.slot = ROOT / f"n{i}"
        task.slot.mkdir()
        run("natural07" + str(i), experiment=task)


if __name__ == "__main__":
    search()
    regression()
