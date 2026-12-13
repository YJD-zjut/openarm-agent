"""Low-cost visual prototype retrieval. RGB and declared selections only."""
import json, time
from pathlib import Path
import cv2, numpy as np


def feature(img, mask=None):
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    ok = (hsv[:, :, 1] > 65) & (hsv[:, :, 2] > 20)
    if mask is not None:
        ok &= mask > 0
    if ok.sum() < 15:
        return None
    h = np.bincount(hsv[:, :, 0][ok] // 10, minlength=18)
    return np.sqrt(h / h.sum())


def pair(p):
    im = cv2.imread(str(p / "far.png"))
    return [feature(im[165:220, x - 22 : x + 22]) for x in (144, 240)]


def decide(proto, items):
    if proto is None or any(x is None for x in items):
        return "U"
    d = [float(proto @ x) for x in items]
    return "LR"[np.argmax(d)] if abs(d[0] - d[1]) > 1e-6 else "U"


def historical():
    f = Path("runs/f83c074573fe4808ac6f0ac9e8fd6b30")
    return feature(
        cv2.imread(str(f / "9e3128d98a2f44ee90599c35f3274dadagentview.png")),
        cv2.imread(str(f / "c8b731e13ae84c0e93a0f4686819ee62.png"), 0),
    )


def replay():
    d = {}
    for l in Path("runs/decisions14/log.jsonl").read_text().splitlines():
        r = json.loads(l)
        d[r["scene"], r["target"], r["view"], r["prior"]] = r["pred"]
    rows = []
    test = [pair(Path("runs/cross14") / str(i)) for i in range(8)]

    def apply(i, t, k, p):
        rows.append(
            dict(train=i, target=t, mode=k, choices=[decide(p, x) for x in test])
        )

    for i in range(16):
        features = pair(Path("runs/identity14") / str(i))
        for t in ("alphabet soup", "tomato sauce"):
            a = d[i, t, "first", "none"]
            blind = d[i, t, "close", "none"]
            for mode, ans in [
                ("initial", a),
                ("repeat", d[i, t, "far", a]),
                ("carry", d[i, t, "close", a]),
                ("blind", blind),
                ("agree", a if a == blind else "U"),
                ("two_views", blind if blind == d[i, t, "side", "none"] else "U"),
            ]:
                apply(
                    i, t, mode, features["LR".index(ans)] if ans in ("L", "R") else None
                )
    apply(-1, "alphabet soup", "historical", historical())
    return rows


if __name__ == "__main__":
    t = time.perf_counter()
    rows = replay()
    elapsed = time.perf_counter() - t
    with open("runs/reuse14.json", "x") as f:
        json.dump(dict(rows=rows, seconds=elapsed), f)
