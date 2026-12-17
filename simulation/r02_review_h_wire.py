"""Independent, offline review of G01/Z01 packets in the fixed H archive."""
import argparse
import base64
import hashlib
import io
import json
from pathlib import Path

import numpy as np
from PIL import Image

from r01_reconcile import require


def read(path):
    return json.loads(path.read_bytes())


def lines(path):
    return [json.loads(line) for line in path.read_bytes().splitlines()]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def image(part):
    header, payload = part["image_url"]["url"].split(",", 1)
    require(header == "data:image/png;base64")
    with Image.open(io.BytesIO(base64.b64decode(payload, validate=True))) as frame:
        return np.asarray(frame)


def review_g01(source):
    summaries = read(source / "r02_g01.json")
    archive = source / "r02_h_review"
    hashes, prefixes = set(), []
    for row in summaries:
        run = archive / row["run"]
        require(all(sha(run / name) == expected for name, expected in row["hashes"].items()))
        wire = run / "1.wire"
        hashes.add(sha(wire))
        trace = lines(run / "trace.jsonl")
        prefixes.append(trace[:47])
        ticks = lines(run / "clock.jsonl")
        samples = {}
        for kind in ("input", "sample"):
            series = [event for event in ticks if event["kind"] == kind]
            require([event["step"] for event in series] == list(range(11, len(trace) + 1)))
            if kind == "sample":
                samples = {event["step"]: event for event in series}
        a, b = samples[15], samples[16]
        velocity = np.subtract(b["eef"], a["eef"]) / (b["sim"] - a["sim"])
        ledger, = run.glob("?" * 32 + ".jsonl")
        events = lines(ledger)
        candidate, = [event for event in events if event["kind"] == "inflight_candidate"]
        outcome, = [event for event in events if event["kind"] == "handoff_result"]
        boundary = candidate["prefix_end_ns"]
        require(samples[47]["ns"] < boundary <= candidate["ready_ns"] < outcome["wall_ns"])
        require(outcome["status"] == "read" and outcome["start"] == outcome["end"] == len(trace))
        parts = read(wire)["messages"][-1]["content"]
        state = json.loads(parts[0]["text"])
        with np.load(run / "tap.npz", allow_pickle=False) as tap:
            require(int(tap["step"]) == 16 and int(tap["capture_ns"]) == candidate["captured"])
            require(np.allclose(tap["velocity"], velocity, rtol=0, atol=1e-12))
            for name, part in zip(("agentview", "robot0_eye_in_hand"), parts[1:], strict=True):
                require(np.array_equal(image(part), tap[name]))
            require(all(state[key] == tap[key].tolist() for key in ("time", "eef", "quat", "velocity", "jaw")))
        call, = read(run / "1.response")["choices"][0]["message"]["tool_calls"]
        require(candidate["call"] == [call["id"], call["function"]["name"], json.loads(call["function"]["arguments"])])
        receipt, = [event for event in events if event["kind"] == "receipt" and event["call_id"] == call["id"]]
        require(receipt["result"]["status"] == "read")
        during = sum(event["kind"] == "input" and candidate["send_ns"] <= event["ns"] <= candidate["response_ns"]
                     for event in ticks)
        print("G01", row["mode"], "input ticks during request", during)
    require(len(hashes) == 1 and all(prefix == prefixes[0] for prefix in prefixes))


def review_z01(source):
    summary = read(source / "r02_z01.json")
    run = source / "r02_h_review" / summary["run"]
    require(all(sha(path) == summary["hashes"][path.name] for path in run.iterdir()))
    result = summary["detail"]["result"]
    camera = result["camera"]
    left, top = result["origin_native"]
    wire = run / "2.wire"
    tile = image(read(wire)["messages"][-1]["content"][0])
    with np.load(run / "2.npz", allow_pickle=False) as full, np.load(run / "1.npz", allow_pickle=False) as low:
        require(np.array_equal(tile, full["rgb"][top:top + 384, left:left + 384]))
        require(full["time"] == low["time"] == result["sim_s"])
        require(np.allclose(full["K"][:2], low[camera + "_K"][:2] * 2))
        require(np.allclose(full["T"], low[camera + "_T"]))
        point = result["center_surface"]
        x, y = point["native_pixel"]
        depth = float(full["z"][y, x])
        require(depth == point["depth_m"])
        world = full["T"] @ np.r_[np.linalg.solve(full["K"], [x + 0.5, y + 0.5, 1]) * depth, 1]
        require(np.allclose(world[:3], point["world_m"], rtol=0, atol=1e-10))
    ledger, = run.glob("?" * 32 + ".jsonl")
    call_id = summary["decision"]["intent"]["call_id"]
    require(any(event["kind"] == "delivery" and event["wire"] == sha(wire)
                and event["accepted_response"] is True and call_id in event["receipt_ids"]
                for event in lines(ledger)))
    print("Z01 native crop, timing, inverse projection and accepted delivery verified")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("simulation", type=Path, help="simulation directory from the frozen H archive")
    args = parser.parse_args()
    review_g01(args.simulation)
    review_z01(args.simulation)
