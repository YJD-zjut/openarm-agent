#!/usr/bin/env python3
"""Offline J4 support/PD history accounting, with native helper replay."""
import argparse
import json
from pathlib import Path
import subprocess

import numpy as np


def candidate_replay(trace, *, stationary_only=False, deadband=.0015):
    """Fixed recorded inputs only. Does not predict the changed robot motion."""
    value = trace[0]["integral_nm"]
    output = [value]
    for before, after in zip(trace, trace[1:]):
        dt = after["stamp"]-before["stamp"]
        speed = abs(after["target"]-before["target"])/dt
        limit = 1e-9 if stationary_only else .03
        error = after["error"]
        if speed <= limit and deadband < abs(error) <= .08:
            value = float(np.clip(value+np.clip(12*error*dt, -.4*dt, .4*dt), -1.5, 1.5))
        output.append(value)
    return np.array(output)


def analyze(rows, native, candidate_native=None):
    before = next(r for r in rows if r["event"] == "send_requested")
    response = [r for r in rows if r["event"] == "response"]
    hold = [r for r in rows if r["event"] == "post_cancel"]
    if len(response) < 2 or not hold:
        raise ValueError("Incomplete response and cancellation evidence")
    t0 = before["actual_source_stamp_sec"]
    trace = []
    for row in response:
        d = row["dynamic"]["openarm_right_joint4"]
        # All three age fields share the snapshot's ROS clock reading.
        stamp = row["actual_source_stamp_sec"]+row["actual_source_age_sec"]-row["dynamic_source_age_sec"]
        values = [d[k] for k in ("mit_position_command", "position", "mit_kp", "mit_kd",
            "mit_velocity_command", "velocity", "integral_torque", "applied_gravity_torque",
            "mit_feedforward_command", "effort")]
        if not np.isfinite([stamp]+values).all():
            raise ValueError("Nonfinite support telemetry")
        if trace and stamp == trace[-1]["stamp"]:
            continue
        if trace and (stamp < trace[-1]["stamp"] or stamp-trace[-1]["stamp"] > .05):
            raise ValueError("Dynamic telemetry discontinuity; cannot replay integral")
        error = d["mit_position_command"]-d["position"]
        trace.append(dict(stamp=stamp, seconds=stamp-t0, target=d["mit_position_command"],
            actual=d["position"], error=error, position_pd_nm=d["mit_kp"]*error,
            damping_nm=d["mit_kd"]*(d["mit_velocity_command"]-d["velocity"]),
            integral_nm=d["integral_torque"], gravity_nm=d["applied_gravity_torque"],
            feedforward_nm=d["mit_feedforward_command"], reported_effort_nm=d["effort"]))
    initial = trace[0]["integral_nm"]
    lines = [str(initial)]+[f'{x["stamp"]:.9f} {x["target"]:.17g} {x["actual"]:.17g}' for x in trace]
    result = subprocess.run([str(native.resolve())], input="\n".join(lines)+"\n",
                            text=True, capture_output=True, check=True)
    predicted = np.array([float(line.split()[1]) for line in result.stdout.splitlines()])
    if len(predicted) != len(trace):
        raise ValueError("Native helper returned incomplete replay")
    observed = np.array([x["integral_nm"] for x in trace])
    p = np.array([x["position_pd_nm"] for x in trace])
    g = np.array([x["gravity_nm"] for x in trace])
    last = trace[-1]
    first_hold = hold[0]["dynamic"]["openarm_right_joint4"]
    reverse_rate = 12*last["error"] if .0015 < abs(last["error"]) <= .08 else 0.
    alternatives = {}
    for name, options in (("stationary_reference_only", dict(stationary_only=True)),
                          ("two_position_code_deadband", dict(deadband=2*25/65535))):
        alternative = candidate_replay(trace, **options)
        alternatives[name] = dict(final_nm=float(alternative[-1]),
            final_minus_observed_nm=float(alternative[-1]-observed[-1]),
            range_nm=[float(alternative.min()), float(alternative.max())],
            at_2_5s_nm=float(alternative[min(range(len(trace)),
                key=lambda i: abs(trace[i]["seconds"]-2.5))]),
            changed_motion_predicted=False, deployable=False)
    if candidate_native is not None:
        replay = subprocess.run([str(candidate_native.resolve())], input="\n".join(lines)+"\n",
                                text=True, capture_output=True, check=True)
        columns = np.array([[float(v) for v in line.split()] for line in replay.stdout.splitlines()])
        if columns.shape != (len(trace), 3) or not np.isfinite(columns).all():
            raise ValueError("J4 candidate replay returned invalid evidence")
        candidate = columns[:, 2]
        if np.max(abs(columns[:, 1]-predicted)) > 1e-9:
            raise ValueError("Disabled candidate differs from existing native helper")
        steps = abs(np.diff(candidate))
        dt = np.diff([x["stamp"] for x in trace])
        if np.any(steps > .4*dt+1e-9) or np.max(abs(candidate)) > 1.5+1e-9:
            raise ValueError("Candidate violates existing torque/slew bounds")
        # One additional measured-hold input tests cancellation arithmetic only.
        # It does not model the robot response to the different torque history.
        hold_stamp = (hold[0]["actual_source_stamp_sec"]+hold[0]["actual_source_age_sec"]-
                      hold[0]["dynamic_source_age_sec"])
        if hold_stamp <= trace[-1]["stamp"]:
            raise ValueError("Cancel sample does not follow response")
        cancel_line = f'{hold_stamp:.9f} {first_hold["mit_position_command"]:.17g} {first_hold["position"]:.17g}'
        cancel_replay = subprocess.run([str(candidate_native.resolve())],
            input="\n".join(lines+[cancel_line])+"\n", text=True, capture_output=True, check=True)
        cancel_candidate = float(cancel_replay.stdout.splitlines()[-1].split()[2])
        alternatives["j4_confirmed_reversal_candidate"] = dict(
            initial_output_minus_retained_nm=float(candidate[0]-initial),
            final_nm=float(candidate[-1]),
            final_minus_observed_nm=float(candidate[-1]-observed[-1]),
            max_feedforward_departure_from_recorded_nm=float(np.max(abs(candidate-observed))),
            range_nm=[float(candidate.min()), float(candidate.max())],
            max_step_nm=float(steps.max()),
            cancel_measured_hold_output_change_nm=float(cancel_candidate-candidate[-1]),
            disabled_native_parity_max_nm=float(np.max(abs(columns[:, 1]-predicted))),
            candidate_minus_disabled_replay_max_nm=float(np.max(abs(candidate-columns[:, 1]))),
            changed_motion_predicted=False, support_preservation_verified=False, deployable=False)
    return dict(initial_integral_nm=initial,
        snapshots=[min(trace, key=lambda x: abs(x["seconds"]-s)) for s in (0., 1., 2.5, 4., 6., 8.)],
        trace_samples=len(trace),
        native_replay_max_error_nm=float(np.max(abs(predicted-observed))),
        native_replay_rmse_nm=float(np.sqrt(np.mean((predicted-observed)**2))),
        native_replay_scope="recorded input reconstruction; no future motion prediction",
        gravity_span_nm=float(np.ptp(g)), gravity_max_abs_nm=float(np.max(abs(g))),
        gravity_cap_nm=3.5,
        feedforward_minus_gravity_and_integral_max_abs_nm=max(abs(x["feedforward_nm"]-
            x["gravity_nm"]-x["integral_nm"]) for x in trace),
        position_pd_range_nm=[float(p.min()), float(p.max())],
        integral_range_nm=[float(observed.min()), float(observed.max())],
        final_integral_rate_if_error_constant_nm_per_s=reverse_rate,
        cancel_position_pd_before_nm=last["position_pd_nm"],
        cancel_position_pd_after_nm=first_hold["mit_kp"]*(first_hold["mit_position_command"]-first_hold["position"]),
        cancel_integral_before_nm=last["integral_nm"],
        cancel_integral_after_nm=first_hold["integral_torque"],
        fixed_recorded_input_candidates=alternatives,
        execution_authorized=False, physical_root_cause_verified=False)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--log", type=Path, action="append", required=True)
    p.add_argument("--native", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--candidate-native", type=Path)
    args = p.parse_args()
    results = {str(path): analyze([json.loads(s) for s in path.read_text().splitlines()], args.native,
                                 args.candidate_native)
               for path in args.log}
    with args.output.open("x") as stream:
        json.dump(results, stream, indent=2, allow_nan=False)
    for path, result in results.items():
        print(path, json.dumps({k:v for k,v in result.items() if k != "snapshots"}))


if __name__ == "__main__":
    main()
