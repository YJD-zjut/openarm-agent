"""Offline outcome extraction. Never called from the dialogue."""
from evaluate import *
from summarize import row
import csv


def metrics(f):
    cfg = read(f / "config.json")
    w = read(f / "window.json")
    data = np.load(f / "physics.npz")
    q = data["qpos"]
    contacts = read(f / "contacts.json")
    offsets = read(f / "layout.json")
    i = next(
        (
            i
            for i, x in enumerate(cfg.get("objects", [[0, 0, 0, "red"]]))
            if x[3] == "red"
        ),
        None,
    )
    b = f"block{i}"

    def state(pos, c):
        if i is None:
            return dict(classification="absent", lift_m=None)
        z = offsets[b] + 2
        names = {x for pair in c if b in pair for x in pair}
        bilateral = all(
            "openarm_right_" + s + "_finger_collision" in names
            for s in ["left", "right"]
        )
        table = "front_table" in names
        h = float(pos[z] - q[40, z])
        category = (
            "held"
            if bilateral and not table and h > 0.005
            else "not_held"
            if table and not bilateral
            else "ambiguous"
        )
        return dict(classification=category, lift_m=h, bilateral=bilateral, table=table)

    points = [state(p["qpos"], p["contacts"]) for p in [*w["T0"], w["T1"], w["T2"]]]
    a, z = points[-2:]
    n = w["T1"]["sample"]
    stable = (
        w["interrupted"] is None
        and len(q) - n >= 100
        and w["T2"]["t"] - w["T1"]["t"] >= 1.199
    )

    def streak(end):
        size = 0
        for j in range(end - 1, -1, -1):
            t = state(q[j], contacts[j])
            if t["classification"] != "held" or t["lift_m"] <= 0.05:
                break
            size += 1
        return size

    first = streak(n)
    last = streak(len(q))
    v = evaluate(f)
    zone = "zone" in cfg
    moved = None
    if i is not None:
        idx = offsets[b]
        moved = float(np.linalg.norm(q[-1, idx : idx + 2] - q[40, idx : idx + 2]))
    ok = bool(
        stable
        and not v["other_disturbance"]
        and (
            v["placed"] and moved > 0.005
            if zone
            else last >= 100 and a["classification"] == "held" and a["lift_m"] > 0.05
        )
    )
    record = dict(
        instant=points,
        follow_complete=stable,
        at_stop_samples=first,
        at_follow_samples=last,
        physical=ok if i is not None else None,
    )
    (f / "truth04.json").write_text(json.dumps(record, indent=1))
    return dict(
        t1=a["classification"],
        t2=z["classification"],
        t1_lift_m=a["lift_m"],
        t1_streak=first,
        t2_streak=last,
        followed=stable,
        physical=record["physical"],
        moved_xy=moved,
        interlock=w["interrupted"],
    )


def results(f):
    extra = metrics(f)
    r = row(f)
    ev = read(f / "events.json")
    return dict(
        **r,
        **extra,
        uncached=r["prompt"] - r["cached"],
        pull=sum(c["tool"] == "get_action_evidence" for c in ev["calls"]),
        post_view=bool(
            r["operations"]
            and any(o["after_operation"] == r["operations"] for o in ev["observations"])
        ),
        follow_wall=read(f / "window.json")["follow_wall_s"],
    )


if __name__ == "__main__":
    rows = [results(Path(f)) for f in sys.argv[1:]]
    out = csv.DictWriter(sys.stdout, fieldnames=list(rows[0]))
    out.writeheader()
    out.writerows(rows)
