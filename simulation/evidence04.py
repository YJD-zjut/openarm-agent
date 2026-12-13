"""Only camera estimates, calibrated transforms, encoders and public receipts."""
import numpy as np
from scipy.spatial.transform import Rotation


def hypothesis(A, B, p, q, quality=True):
    A, B = np.asarray(A), np.asarray(B)
    rel = B @ np.linalg.inv(A)
    theta = float(Rotation.from_matrix(rel[:3, :3]).magnitude())
    predicted = rel[:3, :3] @ p + rel[:3, 3]
    motion = float(np.linalg.norm(predicted - p))
    rigid = float(np.linalg.norm(predicted - q))
    static = float(np.linalg.norm(np.subtract(p, q)))
    state = "inconclusive"
    if not quality or theta > 0.12:
        state = "correspondence_uncertain"
    elif motion >= 0.008:
        if rigid < 0.005 and static - rigid > 0.003:
            state = "rigid_fits_better"
        elif static < 0.005 and rigid - static > 0.003:
            state = "static_fits_better"
        elif min(rigid, static) > 0.008:
            state = "neither_fits"
    return dict(
        comparison=state,
        rigid_m=round(rigid, 5),
        static_m=round(static, 5),
        predicted_displacement_m=round(motion, 5),
        rotation_rad=round(theta, 5),
    )


def compare(old, new):
    result = dict(
        snapshot=new["snapshot"],
        after_operation=new["after_operation"],
        previous=old["snapshot"] if old else None,
        views={},
    )
    for key, v in new["views"].items():
        a = old["views"][key]["estimate"] if old else None
        b = v["estimate"]
        data = dict(
            valid=v["valid_red_depth"],
            red=v["red_pixels"],
            top_m=None if not b else np.round(b["top"], 4).tolist(),
            comparison="insufficient",
        )
        if a and b:
            good = all(max(abs(np.asarray(x["span"]) - 0.05)) <= 0.009 for x in [a, b])
            data.update(hypothesis(old["T"], new["T"], a["top"], b["top"], good))
        result["views"][key] = data
    estimates = [v["estimate"] for v in new["views"].values() if v["estimate"]]
    if len(estimates) > 1:
        result["view_gap_m"] = round(
            float(np.linalg.norm(np.subtract(*[v["top"] for v in estimates]))), 5
        )
        if result["view_gap_m"] > 0.007:
            result["conflict"] = True
            for d in result["views"].values():
                d["comparison"] = "correspondence_uncertain"
    return result


def detail(old, new):
    return dict(
        summary=compare(old, new),
        current=new,
        prior=old,
        assumption="visible top proxy, no track guarantee; consistency alone cannot establish possession",
    )


def receipt(o):
    return {
        k: o[k]
        for k in "operation_number attempt_id status reason halted partial refresh_required gripper_outcome".split()
        if k in o
    }


def body(o, full):
    data = receipt(o)
    data.update(
        observation_before=o["observation_before"],
        actual_base=o["actual_base"],
        slide_m=o["body"]["slide_m"],
    )
    if "error" in o:
        data["endpoint_error"] = o["error"]
    if full:
        data.update(
            intent=o["intent"],
            body=o["body"],
            stages=o["stages"],
            goal=o.get("goal_tcp"),
        )
    return data


def expand(record, key):
    if key not in record:
        raise ValueError("unknown evidence ID")
    return record[key]
