"""Exploratory: discrimination within a regime versus threshold transfer."""
from score15b import *


def audit():
    answer = {}
    for phase in ["test", "transfer"]:
        groups = defaultdict(list)
        for row in rows(phase):
            if row["status"] == "completed":
                groups[str((row["gain"], row["width"]))].append(row)
        for key, group in groups.items():
            levels = sorted(set(r["grams"] for r in group))
            result = {}
            for f in ["gap", "j1", "ratio"]:
                low, high = [
                    [signals(r["gap"], r["err"])[f] for r in group if r["grams"] == v]
                    for v in levels
                ]
                margin = min(high) - max(low)
                result[f] = dict(
                    n=len(low) + len(high), margin=margin, separated=bool(margin > 0)
                )
            answer[key] = result
    (R / "ranks15b.json").write_text(json.dumps(answer, indent=2))
    print(
        {
            k: [round(v[f]["margin"], 8) for f in ("gap", "j1", "ratio")]
            for k, v in answer.items()
        }
    )


if __name__ == "__main__":
    audit()
