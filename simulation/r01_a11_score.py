"""Privileged, post-answer only. No feedback channel to policy."""
import time, json
import numpy as np
from r01_a11_guard import SIDE, EXT
from r01_reconcile import require


def read(path):
    return list(map(json.loads, path.read_text().splitlines()))


def evidence(folder, n, prefix=None):
    rows = read(folder / "a11.jsonl")
    trace = read(folder / "trace.jsonl")
    require(len(trace) == n and len([x for x in rows if not x["terminal"]]) == 25 * n)
    i = 0
    for x in rows:
        require(not x["error"] and abs(x["time"] - i * 0.002) < 1e-8)
        if not x["terminal"]:
            i += 1
    if prefix is not None:
        from r01_d046 import score_history
        score_history(folder,rows,prefix)
        return rows
    require(
        rows[-1]["terminal"]
        and not any(
            r["error"] or r["receipt"]["status"] != "segment_finished"
            for r in read(folder / "boundary.jsonl")
        )
    )
    return rows


def assess(rows, target):
    other = "19" if target == "21" else "21"
    start = rows[0]["objects"]
    x = rows[-1]
    o = x["objects"][target]
    dz = o["xyz"][2] - start[target]["xyz"][2]
    # Use actual initial support penetration as resolution floor, not a lift goal.
    tol = abs(start[target]["clearance"])
    result = dict(
        dz_m=dz, above_30mm=dz > 0.030, clearance=o["clearance"], tolerance=tol
    )

    def held(r, b):
        return {SIDE[a] for a, j, ok in r["fingers"] if ok and str(j) == b} == {0, 1}

    if any(
        held(r, other)
        and not r["objects"][other]["links"]
        and r["objects"][other]["clearance"] > abs(start[other]["clearance"])
        and r["objects"][other]["xyz"][2]
        > start[other]["xyz"][2] + abs(start[other]["clearance"])
        for r in rows
    ):
        reason = "non_target_lift"
    elif held(x, other):
        reason = "other_held"
    elif o["links"]:
        reason = "supported"
    elif not held(x, target) or not x["facts"]["opposed_recent"]:
        reason = "unknown_contact"
    elif min(dz, o["clearance"]) <= tol:
        reason = "unknown_clearance"
    elif not any(
        r["action"] == "carry"
        and held(r, target)
        and not r["objects"][target]["links"]
        and r["tcp"][2] < x["tcp"][2] - tol
        and r["objects"][target]["xyz"][2] < o["xyz"][2] - tol
        and np.linalg.norm(np.subtract(r["objects"][target]["rel"], o["rel"])) <= 0.008
        for r in rows[
            1
            + max((i for i, z in enumerate(rows) if not held(z, target)), default=-1) :
        ]
    ):
        reason = "unknown_comotion"
    else:
        reason = "eligible"
    return dict(result, reason=reason)


def extension(a, tail, target):
    require(len(tail) == 126 and tail[-1]["terminal"])
    for j, r in enumerate(tail):
        require(
            r["ctrl"] == a["ctrl"] and abs(r["time"] - a["time"] - 0.002 * j) < 1e-8
        )
        require(r["index"] == ([j // 25 + 1, j % 25 + 1] if j < 125 else [5, 26]))
        require(not r["error"])
        o = r["objects"][target]
        if o["links"]:
            return "support"
        if not r["facts"]["opposed_recent"] or {
            SIDE[g] for g, b, ok in r["fingers"] if ok and str(b) == target
        } != {0, 1}:
            return "unknown_contact"
        if np.linalg.norm(np.subtract(o["rel"], a["objects"][target]["rel"])) > 0.008:
            return "unknown_slip"
    return "short_hold"


def evaluate(s, kind, deadline):
    folder = s.arm.run / "evaluation"
    target = "19" if kind in ("02", "K1W", "K1") else "21"
    n = s.current()["steps"]
    rows = evidence(folder, n,getattr(s,"prefix46",None))
    start = next(
        i for i, x in enumerate(rows) if x["terminal"] and x["key"][0] == "init"
    )
    rows = rows[start:]
    result = assess(rows, target)
    (folder / "t0.json").write_text(json.dumps(result))
    if s.readonly or result["reason"] != "eligible":
        return
    require(time.monotonic() + s.arm.wait_seconds < deadline)
    r = s.extend()
    require(r["status"] == "motion_completed" and r["steps"] == n + EXT)
    tail = evidence(folder, n + EXT,getattr(s,"prefix46",None))[start + len(rows) :]
    require(all(x["u"] == [0] * 7 for x in read(folder / "trace.jsonl")[-EXT:]))
    verdict = extension(rows[-1], tail, target)
    if verdict == "short_hold" and any(
        min(
            r["objects"][target]["clearance"],
            r["objects"][target]["xyz"][2] - rows[0]["objects"][target]["xyz"][2],
        )
        <= result["tolerance"]
        for r in tail
    ):
        verdict = "unknown_clearance"
    (folder / "extension.json").write_text(json.dumps(dict(verdict=verdict, receipt=r)))
