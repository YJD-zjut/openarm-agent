"""Reconstruct proposed place waypoints from archived tool messages, no motion."""
from pathlib import Path
import json
import numpy as np
from limits13 import preflight


def review(f):
    items, plans, calls = {}, {}, {}
    with np.load(f / "0.npz") as d:
        base, surf = map(float, (d["base_z"], d["surface"]))
    delta = None
    for msg in json.loads((f / "history.json").read_text()):
        for c in msg.get("tool_calls") or []:
            calls[c["id"]] = c["function"]
        if msg["role"] != "tool":
            continue
        r = json.loads(msg["content"])
        fn = calls[msg["tool_call_id"]]
        n = fn["name"]
        if "error" in r:
            continue
        a = json.loads(fn["arguments"])
        if "center_xy_m" in r:
            items[r["id"]] = r
        if "options" in r:
            for p in r["options"]:
                plans[p["preview_id"]] = (
                    np.asarray(p["contact_m"][:2])
                    - items[a["object_id"]]["center_xy_m"]
                )
        if n == "execute_grasp_attempt" and r.get("status") == "motion_completed":
            delta = plans[a["preview_id"]]
        if n == "place_on_support" and "before" in r:
            t = items[a["target_id"]]
            x = np.r_[delta + t["center_xy_m"], t["high_m"] + 0.037]
            up = x + [0, 0, 0.065]
            start = r["before"]["position_world_m"]
            try:
                preflight(start, [up, x, up], base, surf)
                issue = None
            except ValueError as err:
                issue = str(err)
            yield dict(
                case=f.name,
                segment_m=float(np.linalg.norm(up - start)),
                preflight=issue,
                original=r.get("reason"),
            )


if __name__ == "__main__":
    for group in ("engine13", "resume13"):
        for p in sorted(Path("runs", group).glob("*/run.json")):
            for result in review(Path("runs") / json.loads(p.read_text())["run"]):
                print(json.dumps(dict(result, key=p.parent.name)))
