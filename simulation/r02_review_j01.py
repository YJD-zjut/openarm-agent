"""Independent reproduction of the J01 packet and physical parity review."""
import argparse
import hashlib
import json
import math
from pathlib import Path

from r01_reconcile import digest, require
from r02_core_trial_audit import audit_turn


def read_rows(path):
    return [json.loads(line) for line in path.read_bytes().splitlines()]


def review(evidence, summaries):
    results = {}
    traces = {}
    for summary in json.loads(summaries.read_bytes()):
        arm = summary["arm"]
        root = evidence / arm
        log, = root.glob("?" * 32 + ".jsonl")
        events = read_rows(log)
        protocol, = [event for event in events if event["kind"] == "joint_protocol"]
        final, = [event["state"] for event in events if event["kind"] == "joint_end"]
        goal = protocol["goal"]["xyz_m"]
        trace = read_rows(root / "trace.jsonl")
        audits = read_rows(root / "audit.jsonl")
        raw_trace = (root / "trace.jsonl").read_bytes()
        traces[arm] = raw_trace.splitlines()
        require(hashlib.sha256(raw_trace).hexdigest() == summary["trace"])
        require([row["step"] for row in trace] == list(range(1, final["steps"] + 1)))
        require(math.isclose(math.dist(final["eef"], goal) * 1e3, summary["mm"], abs_tol=1e-9))

        expected_start = 0
        for audit in audits:
            require(audit["start"] == expected_start)
            require(audit["scans"] == 25 * (audit["end"] - audit["start"]))
            require(not (audit["errors"] or audit["late"] or audit["events"]))
            expected_start = audit["end"]
        require(expected_start == final["steps"])
        boundaries = [event["proof"] for event in events if event["kind"] == "boundary"]
        require(len(boundaries) == len(audits) - 1)
        for proof, audit in zip(boundaries, audits[1:]):
            require(proof["audit_hash"] == digest(audit))
        tokens = 0
        turns = []
        for wire in sorted(root.glob("*.wire"), key=lambda p: int(p.stem)):
            turn = int(wire.stem)
            offer, = [event for event in events
                      if event["kind"] == "core_offer" and event["turn"] == turn]
            analyzed = audit_turn(wire.read_bytes(), wire.with_suffix(".response").read_bytes(),
                                  events, turn=turn, offer=offer)
            require(analyzed["accepted_response"] is True)
            tokens += analyzed["usage"]["total_tokens"]
            turns.append(analyzed)
        require(tokens == summary["tokens"])
        results[arm] = {"steps": final["steps"], "tokens": tokens, "mm": summary["mm"],
                        "dispatches": [event["cmd"] for event in events if event["kind"] == "dispatch"],
                        "turns": turns}
    require(traces["E0"] == traces["E2"][:10] and traces["E2"] == traces["E3"])
    require(results["E2"]["dispatches"] == results["E3"]["dispatches"])
    require(not results["E0"]["dispatches"])
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("evidence", type=Path)
    parser.add_argument("summaries", type=Path)
    args = parser.parse_args()
    result = review(args.evidence, args.summaries)
    for arm, values in result.items():
        print(arm, "steps", values["steps"], "tokens", values["tokens"], "error_mm", values["mm"])
    print("E0 initial states and E2/E3 full traces match")
