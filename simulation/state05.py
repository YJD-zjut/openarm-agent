"""Public evidence only. No simulation or evaluator dependency."""
from time import perf_counter

SEM = (
    " 右手slide_m是openarm_right_finger_joint1的单侧实测位移，"
    "finger_joint1、finger_joint2分别沿TCP的-Y、+Y向外增大，单位m。"
    "两者是编码器反馈，非指令值。按平行刚指碰撞网格，名义最窄内隙约为两侧位移之和加0.00028m。"
    "忽略形变、倾斜和接触深度差异。此几何量不测力或接触。"
)


def gap(snapshot):
    joints = snapshot["joint_state"]
    return round(
        sum(
            joints["position"][
                joints["name"].index("openarm_right_finger_joint" + str(i))
            ]
            for i in (1, 2)
        )
        + 0.00028,
        6,
    )


def enrich(snapshot):
    snapshot["encoder_nominal_gap_m"] = gap(snapshot)


def estimate(after, evidence):
    # Applies only to a close command followed by attempted translation,
    # one compatible cube, no other possible blocker.
    start = perf_counter()
    width = gap(after)
    pinch = "held" if width > 0.030 else "not_held" if width < 0.026 else "unknown"
    votes = {v["comparison"] for v in evidence["views"].values()}
    rigid, still = "rigid_fits_better" in votes, "static_fits_better" in votes
    visual = "unknown" if rigid == still else "held" if rigid else "not_held"
    bounded = "not_held" if width > 0.080 else pinch
    both = visual if visual == pinch else "unknown"
    return dict(
        gap=width,
        bounded=bounded,
        pinch=pinch,
        visual=visual,
        agreement=both,
        kernel_us=(perf_counter() - start) * 1e6,
    )
