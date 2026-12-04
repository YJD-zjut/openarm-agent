#!/usr/bin/env python3
"""Read saved probe evidence and compute FK comparisons; never imports ROS."""
import argparse
import json
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from controllers.serial_chain_kinematics import SerialChainKinematics
from alignment.probe_contract import JointArrivalGate


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--session", type=Path, required=True)
    parser.add_argument("--later-hold", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    kin = SerialChainKinematics.from_urdf_file(
        ROOT / "generated/v10_bimanual_stock_gravity.urdf", "right")
    load = lambda p: json.loads(p.read_text())
    probe = load(args.session / "probe.json")
    event = load(args.session / "discrete_tracking.json")[0]
    trace = load(args.session / "jtc_response_trace.json")
    later = load(args.later_hold)["samples"]
    actual = np.array(event["before"]["q"])
    reference = np.array(event["command_start_rad"])
    command = np.array(event["joint_command_rad"])
    solved = np.array(event["predicted_actual_joints_rad"])
    end = np.array(event["after"]["q"])
    base = np.array(probe["origin_matrix"])
    desired = base[:3, 3] + [.002, 0, 0]
    states = dict(before_actual=actual, before_reference=reference,
                  ik_solution=solved, sent_command=command,
                  after_actual=end, later_actual=np.array(later[0]["actual_rad"]))
    result = {"offline_only": True, "physical_kinematics_verified": False,
              "desired_base_xyz_m": desired.tolist(), "states": {}}
    for name, q in states.items():
        xyz = kin.forward(q)[:3, 3]
        result["states"][name] = {
            "joints_rad": q.tolist(), "fk_xyz_m": xyz.tolist(),
            "fk_minus_before_actual_mm": ((xyz-kin.forward(actual)[:3, 3])*1000).tolist(),
            "fk_minus_desired_mm": ((xyz-desired)*1000).tolist()}
    result["joint_comparison"] = [dict(
        joint=i+1, before_actual_rad=float(actual[i]),
        before_reference_rad=float(reference[i]), new_command_rad=float(command[i]),
        ik_solution_rad=float(solved[i]), after_actual_rad=float(end[i]),
        command_delta_deg=float(np.rad2deg(command[i]-reference[i])),
        actual_delta_deg=float(np.rad2deg(end[i]-actual[i])),
        initial_reference_error_deg=float(np.rad2deg(reference[i]-actual[i])),
        final_command_error_deg=float(np.rad2deg(command[i]-end[i]))) for i in range(7)]
    t0 = trace[0]["received_monotonic"]
    result["trace_checkpoints"] = []
    gate = JointArrivalGate(solved)
    accepted = []
    for row in trace:
        if gate.update(row["ros_timestamp"], row["actual_rad"]):
            accepted.append(row["ros_timestamp"])
    result["offline_joint_arrival_replay"] = {
        "joint_tolerance_rad":gate.tolerance,"stable_seconds":gate.duration,
        "accepted_count":len(accepted),
        "note":"Candidate joint gate supplements, never replaces FK and physical checks"}
    for seconds in (0, 2.7, 4.7, 8, 12, 15):
        row = min(trace, key=lambda r: abs(r["received_monotonic"]-t0-seconds))
        q = np.array(row["actual_rad"])
        ref = np.array(row["controller_reference_rad"])
        result["trace_checkpoints"].append(dict(
            seconds=row["received_monotonic"]-t0,
            reference_minus_command_deg=np.rad2deg(ref-command).tolist(),
            command_minus_actual_deg=np.rad2deg(command-q).tolist(),
            fk_minus_desired_mm=((kin.forward(q)[:3, 3]-desired)*1000).tolist()))
    result["later_gap_from_motion_before_sec"] = later[0]["host_monotonic"]-event["before"]["host_monotonic"]
    result["later_integral_first_snapshot"] = {
        n: v.get("integral_torque") for n, v in later[0]["dynamic"].items()}
    result["later_reference_matches_sent_command"] = bool(np.allclose(
        later[0]["reference_rad"], command, atol=1e-12, rtol=0))
    result["support_offset_identity_max_error_rad"] = float(np.max(np.abs(
        command-(reference+solved-actual))))
    with args.output.open("x") as f:
        json.dump(result, f, indent=2)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
