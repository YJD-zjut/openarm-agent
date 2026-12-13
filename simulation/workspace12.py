"""Read-only counterfactual for the fixed world-height check. Never authorizes motion."""
from score12 import trials, read, Path, np, json


def plane(f):
    with np.load(f / "0.npz") as d:
        k = d["agentview_K"]
        T = d["agentview_T"]
        z = d["agentview_z"]
        y, x = np.indices(z.shape)
        h = (
            z
            * (
                T[2, 0] * (x - k[0, 2]) / k[0, 0]
                + T[2, 1] * (y - k[1, 2]) / k[1, 1]
                + T[2, 2]
            )
            + T[2, 3]
        )
        # Horizontal surfaces only. Return strongest quantized height and its support.
        flat = (np.hypot(*np.gradient(h)) < 0.0007) & np.isfinite(h) & (z > 0) & (z < 2)
        bins, count = np.unique(np.round(h[flat] / 0.005), return_counts=True)
        j = count.argmax()
        return float(bins[j] * 0.005), int(count[j])


def inspect(f):
    surface, n = plane(f)
    msgs = read(f / "history.json")
    plans = {}
    proposals = []
    for m in msgs:
        if m["role"] == "tool":
            for o in json.loads(m["content"]).get("options", []):
                plans[o["preview_id"]] = o
        for call in m.get("tool_calls") or []:
            if call["function"]["name"] != "execute_grasp_attempt":
                continue
            try:
                o = plans[json.loads(call["function"]["arguments"])["preview_id"]]
            except (KeyError, ValueError):
                continue
            z = o["contact_m"][2]
            proposals.append(
                dict(
                    contact_z=z,
                    approach_z=z + 0.085,
                    relative_z=z - surface,
                    world_z_valid=0.9 <= z <= 1.35 and 0.9 <= z + 0.085 <= 1.35,
                    mode=o["mode"],
                )
            )
    return dict(surface_m=surface, pixels=n, proposals=proposals)


if __name__ == "__main__":
    for row in trials():
        print(json.dumps(dict(key=row["key"], **inspect(Path("runs") / row["run"]))))
