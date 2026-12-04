#!/usr/bin/env python3
"""Replay recorded MIT outputs through a socket-free native SDK fixture."""
import argparse
import json
from pathlib import Path
import subprocess

import numpy as np


def analyze(rows, codec):
    plan = next(r["plan"] for r in rows if r["event"] == "plan")
    before = next(r for r in rows if r["event"] == "send_requested")
    response = [r for r in rows if r["event"] == "response"]
    if len(response) < 2:
        raise ValueError("No response observation; cannot assess tracking")
    gaps = np.diff([r["actual_source_stamp_sec"] for r in response])
    if not np.isfinite(gaps).all() or np.any(gaps <= 0) or np.max(gaps) > .25:
        raise ValueError("Discontinuous response feedback")
    final = response[-1]
    tail = [r for r in response if final["actual_source_stamp_sec"]-r["actual_source_stamp_sec"] <= 1.]
    records = [before] + response
    encoded_input = []
    for row in records:
        for i in range(1, 8):
            d = row["dynamic"][f"openarm_right_joint{i}"]
            values = [d[k] for k in ("mit_kp", "mit_kd", "mit_position_command",
                                     "mit_velocity_command", "mit_feedforward_command")]
            if not np.isfinite(values).all():
                raise ValueError("Nonfinite MIT output")
            encoded_input.append(" ".join(map(str, [i]+values)))
    result = subprocess.run([str(codec.resolve())], input="\n".join(encoded_input)+"\n",
                            text=True, capture_output=True, check=True)
    encoded = [json.loads(line) for line in result.stdout.splitlines()]
    if len(encoded) != len(records)*7:
        raise ValueError("Native replay returned incomplete evidence")
    joints = []
    for i in range(7):
        k = f"openarm_right_joint{i+1}"
        d = final["dynamic"][k]
        replay = encoded[(len(records)-1)*7+i]
        original = encoded[i]
        samples = [r["dynamic"][k] for r in response]
        actual = float(np.median([r["q"][i] for r in tail]))
        joints.append(dict(joint=i+1,
            expected_delta_rad=plan["solution_rad"][i]-before["q"][i],
            actual_delta_rad=actual-before["q"][i],
            reference_endpoint_error_rad=final["reference"][i]-plan["solution_rad"][i],
            host_mit_endpoint_error_rad=d["mit_position_command"]-plan["solution_rad"][i],
            sdk_position_code_change=replay["position_code"]-original["position_code"],
            max_sdk_position_quantization_error_rad=max(abs(encoded[j*7+i]["q"]-
                records[j]["dynamic"][k]["mit_position_command"]) for j in range(len(records))),
            final_decoded_mit=replay,
            integral_range_nm=[min(s["integral_torque"] for s in samples),
                               max(s["integral_torque"] for s in samples)],
            final_host_position_pd_term_nm=d["mit_kp"]*(d["mit_position_command"]-final["q"][i]),
            final_reported_effort_nm=d["effort"]))
    return dict(joints=joints, response_samples=len(response),
                evidence="host telemetry plus offline native SDK replay; not captured CAN delivery",
                physical_root_cause_verified=False, execution_authorized=False)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--log", type=Path, required=True)
    p.add_argument("--codec", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    args = p.parse_args()
    result = analyze([json.loads(line) for line in args.log.read_text().splitlines()], args.codec)
    with args.output.open("x") as stream:
        json.dump(result, stream, indent=2, allow_nan=False)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
