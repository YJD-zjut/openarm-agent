"""Secondary audit, including pre-contact negative control and missingness."""
from score15b import *


def check(phase):
    groups = defaultdict(list)
    counts = Counter()
    stats = defaultdict(list)
    for r in rows(phase):
        d = R / r["run"]
        q = np.load(d / "physics.npz")
        adr = read(d / "layout.json")["block0"]
        counts["runs"] += 1
        counts["lift"] += int(q["qpos"][-1, adr + 2] - q["qpos"][40, adr + 2] > 0.05)
        counts["complete"] += int(r["status"] == "completed")
        counts["wall_s"] += r["wall"]
        counts["sim_s"] += r["t"]
        width = read(d / "config.json")["shapes09"][0][1][0] * 1000
        assert width == r.get("width", 44)
        key = (r["seed"], r["gain"], width)
        if r["status"] == "completed":
            close = next(s for s in read(d / "stages.json") if s["label"] == "close")
            i = np.searchsorted(q["time"], close["initial_time"]) - 1
            pre = q["ctrl"][i, 8:15] - q["qpos"][i, 9:16]
            stats[str(key[1:] + (r["grams"],))].append(
                [r["gap"], 1e6 * r["err"][0], 1e6 * r["err"][4]]
            )
        else:
            pre = None
        groups[key].append((r, pre))
    for (a, x), (b, y) in groups.values():
        assert a["grams"] != b["grams"]
        counts["pairs"] += 1
        counts["same_patch"] += int("view" in a and a["view"] == b.get("view"))
        counts["same_depth_pair"] += int(
            all(a[c + "depth"] == b[c + "depth"] for c in ["d415", "d435"])
        )
        counts["same_mm_pair"] += int(
            all(a[c + "mm"] == b[c + "mm"] for c in ["d415", "d435"])
        )
        if x is not None and y is not None:
            counts["complete_pairs"] += 1
            counts["equal_pre_1urad"] += int(
                np.array_equal(np.round(1e6 * x), np.round(1e6 * y))
            )
            counts["matched_status"] += 1
        elif x is None and y is None:
            counts["matched_status"] += 1
    return dict(
        summary=counts,
        mean_gap_mm_j1_j5_urad={
            k: np.mean(v, axis=0).tolist() for k, v in stats.items()
        },
    )


if __name__ == "__main__":
    result = {s: check(s) for s in ("dev", "test", "transfer")}
    (R / "controls15b.json").write_text(json.dumps(result, indent=2))
    for k, v in result.items():
        print(k, v["summary"])
