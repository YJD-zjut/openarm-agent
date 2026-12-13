"""Both possible choices on each frozen layout. No object labels or reward."""
from bridge11 import Arm, Image, np, HERE, json
import time


def execute(i, side):
    t = time.perf_counter()
    arm = Arm(dict(initial=0, fixture14=i))
    rec = dict(scene=i, choice=side, run=arm.run.name)
    try:
        arm.observe()
        ref = np.array(Image.open(HERE / "runs/cross14" / str(i) / "far.png"))
        rec["pixel_mae"] = float(
            np.abs(arm.data["agentview"].astype(float) - ref).mean()
        )
        if rec["pixel_mae"] > 1:
            raise ValueError("replay_mismatch")
        # Known lab rig windows, fixed before trials, not a learned detector.
        x = 375 if side == "L" else 625
        item = arm.measure("agentview", "can", [x - 52, 430, x + 52, 570], arm.snap)
        rec["item"] = item
        opts = arm.preview(item["id"])
        rec["preview"] = opts
        if not opts["options"]:
            raise ValueError("no_candidate")
        arm.grasp(opts["options"][0]["preview_id"])
        rec["result"] = "lift_motion"
    except ValueError as e:
        rec["result"] = str(e)
    finally:
        rec["end"] = arm.state()
        arm.close()
        rec["wall"] = time.perf_counter() - t
    return rec


if __name__ == "__main__":
    with (HERE / "runs/branches14.jsonl").open("x") as out:
        for i in range(8):
            for side in "LR" if i % 2 == 0 else "RL":
                print(json.dumps(execute(i, side)), file=out, flush=True)
