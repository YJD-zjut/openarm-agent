"""Offline scoring only. Never import in a body adapter."""
from pathlib import Path
from score11 import audit, read
import numpy as np, json, sys


def trials():
    base = Path("runs/frozen12")
    for k, i in read(base / "freeze.json")["order"]:
        key = f"{k}{i}"
        slots = [
            p
            for p in (base / key, Path("runs/recover12") / key)
            if (p / "run.json").exists()
        ]
        if len(slots) != 1:
            raise ValueError(f"{key} has {len(slots)} sessions")
        f = Path("runs") / read(slots[0] / "run.json")["run"]
        r = audit(f)
        actions = read(f / "events.json")["calls"]
        hits = [
            x["step"]
            for x in map(
                json.loads, (f / "evaluation/trace.jsonl").read_text().splitlines()
            )
            if x["success"] and x["step"] > 10
        ]
        r.update(
            key=key,
            predicate=bool(hits),
            retained=bool(r["withdraw"] and r["final"]),
            first_after_settle=min(hits, default=None),
            after_hit_breaks=sum(b != a + 1 for a, b in zip(hits, hits[1:])),
            setup=read(f / "events.json")["setup_s"],
            actions=r["steps"] - 10,
            preview_s=sum(
                c["s"] for c in actions if c["tool"] == "prepare_grasp_preview"
            ),
            initial_z=float(np.load(f / "0.npz")["eef"][2]),
            operations=[
                (c["tool"], c["result"].get("reason"))
                for c in actions
                if "before" in c["result"]
            ],
            heights=[c["result"]["high_m"] for c in actions if "high_m" in c["result"]],
        )
        yield r


def judgments():
    for i in range(10):
        f = Path("runs/judgment12") / str(i)
        src = Path("runs") / read(f / "run.json")["run"]
        start = read(src / "layout.json")["block0"]
        end = read(src / "window.json")["T1"]["sample"] if i == 6 else None
        xyz = np.load(src / "physics.npz")["qpos"][:end, start : start + 3][-100:]
        drift = float(np.linalg.norm(xyz - xyz[-1], axis=1).max() * 1000)
        for mode in ["static", "given", "optional"]:
            responses = [read(p) for p in sorted((f / mode).glob("*.response.json"))]
            last = responses[-1]["response"]["choices"][0]["message"]
            pred = (last.get("content") or "").strip().lower()
            truth = "moving" if drift >= 2 else "stable"
            time_s = sum(a["s"] for a in responses)
            usage = [a["response"]["usage"] for a in responses]
            yield dict(
                case=i,
                mode=mode,
                truth=truth,
                drift_mm=drift,
                pred=pred,
                correct=truth == pred,
                valid=pred in ["stable", "moving", "unknown"],
                s=time_s,
                requests=len(usage),
                obs_wall_s=sum(o["dt"] for o in read(f / "obs.json")),
                prompt=sum(a["prompt_tokens"] for a in usage),
                output=sum(a["completion_tokens"] for a in usage),
                cached=sum(a["prompt_tokens_details"]["cached_tokens"] for a in usage),
                reasoning=sum(
                    a["completion_tokens_details"]["reasoning_tokens"] for a in usage
                ),
            )


if __name__ == "__main__":
    for r in (trials if sys.argv[1] == "trials" else judgments)():
        print(json.dumps(r, ensure_ascii=False))
