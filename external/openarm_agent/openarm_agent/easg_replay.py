"""Run the recorded and synthetic EASG cases using only the local mock."""
import argparse
import json
from dataclasses import replace
from datetime import datetime, timezone
from math import isclose
from pathlib import Path

from .agent import replay_easg_approach
from .easg import ApproachObservation, Clearance
from .mock_gateway import MockGateway


DELTA = (0, 0, 0.005)


def exercise(replies, metadata):
    cases = {}

    def run_case(name, reply, observation, expected_error=None):
        bridge = MockGateway(approach_observation=observation)
        case = replay_easg_approach(reply, bridge=bridge, delta_tcp_m=DELTA)
        targets = bridge.executor.approach_targets
        case["mock_pose_targets"] = targets
        case["synthetic_observation"] = observation.synthetic
        case["mock_action_calls"] = len(targets)
        if expected_error:
            case["passed"] = (
                case["approach"]["status"] == "rejected"
                and expected_error in case["approach"]["error"]
                and not targets
                and case["recovery"]["next_skill"] == "observe"
                and case["recovery"]["performed"]
            )
        else:
            case["passed"] = (
                case["approach"]["success"] is True and len(targets) == 1
                and isclose(targets[0][0][3] - observation.T_base_tcp[0][3], 0.005)
                and targets[0][0][:3] == observation.T_base_tcp[0][:3]
                and targets[0][1:] == observation.T_base_tcp[1:]
            )
        cases[name] = case

    for name, reply in replies.items():
        item = metadata[name]
        # Historical metadata has no timestamp, version, authenticated pose or path certificate.
        run_case(name, reply, ApproachObservation(
            None, None, item["extrinsic_status"], None, None,
        ), "approach_path_not_confirmed")
        cases[name]["source_metadata"] = item

    transform = ((0, 0, 1, 0.30), (0, 1, 0, -0.10), (-1, 0, 0, 0.20), (0, 0, 0, 1))
    valid = ApproachObservation(
        "0", datetime.now(timezone.utc), "verified", transform, Clearance("0", DELTA, True),
        synthetic=True,
    )
    reply = replies["B"]
    run_case("synthetic_pass", reply, valid)
    run_case("synthetic_wrong_revision", reply, replace(valid, revision="other"),
             "observation_revision_mismatch")
    run_case("synthetic_wrong_clearance_revision", reply,
             replace(valid, clearance=replace(valid.clearance, revision="other")),
             "clearance_revision_mismatch")
    run_case("synthetic_wrong_segment", reply,
             replace(valid, clearance=replace(valid.clearance, delta_tcp_m=(0, 0, 0.010))),
             "clearance_segment_mismatch")
    return {"real_robot_action_calls": 0, "cases": cases}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("replies", type=Path)
    parser.add_argument("metadata", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    replies = {name: (args.replies / f"{name}.model.json").read_text() for name in ("A", "B")}
    report = exercise(replies, json.loads(args.metadata.read_text()))
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2, default=str) + "\n")
    for name, case in report["cases"].items():
        print(name, case["passed"], case["approach"]["error"], case["mock_pose_targets"])
    return int(not all(case["passed"] for case in report["cases"].values()))


if __name__ == "__main__":
    raise SystemExit(main())
