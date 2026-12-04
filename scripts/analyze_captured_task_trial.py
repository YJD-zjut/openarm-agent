#!/usr/bin/env python3
"""Offline candump -L -x decoder and bounded-trial comparison. No CAN I/O."""
import argparse
from collections import Counter
import json
from pathlib import Path

import numpy as np
import yaml


def parse_frame(line):
    if not line.startswith("("):
        if "drop" in line.lower():
            raise ValueError("Capture reports dropped frames")
        if line.strip() and not line.startswith("The socket receive buffer size was adjusted"):
            raise ValueError("Unexpected capture diagnostic: " + line.strip())
        return None
    stamp, interface, packet, direction = line.split()
    if direction not in ("R", "T"):
        raise ValueError("Missing RX/TX evidence")
    if "##" in packet:
        identifier, payload = packet.split("##")
        int(payload[0], 16)  # CAN FD flags, not a data byte.
        payload = payload[1:]
    else:
        identifier, payload = packet.split("#")
    return dict(timestamp=float(stamp[1:-1]), interface=interface,
                can_id=int(identifier, 16), data=bytes.fromhex(payload), direction=direction)


def decode(frame):
    b = frame["data"]
    if len(b) != 8:
        raise ValueError("Expected eight-byte MIT payload")
    if frame["direction"] == "T":
        q = (b[0] << 8) | b[1]
        return dict(position_code=q, position_rad=q*25/65535-12.5,
                    kp=(((b[3] & 15) << 8) | b[4])*500/4095,
                    kd=((b[5] << 4) | (b[6] >> 4))*5/4095)
    q = (b[1] << 8) | b[2]
    return dict(position_code=q, position_rad=q*25/65535-12.5,
                status=b[0] >> 4, motor_id=b[0] & 15)


def cadence(frames):
    if len(frames) < 2:
        raise ValueError("Missing command/feedback frames")
    gaps = np.diff([f["timestamp"] for f in frames])
    if np.any(gaps < 0):
        raise ValueError("CAN timestamps moved backwards")
    return dict(count=len(frames), median_gap_s=float(np.median(gaps)),
                max_gap_s=float(gaps.max()))


def joint_response(samples, plan, start):
    from alignment.task_motion_metrics import _first_sustained
    t = np.array([r["actual_source_stamp_sec"] for r in samples])-start
    q = np.array([r["q"] for r in samples], float)
    if (len(t) < 2 or q.shape != (len(t), 7) or not np.isfinite(t).all() or
            not np.isfinite(q).all() or np.any(np.diff(t) <= 0) or np.max(np.diff(t)) > .25):
        raise ValueError("Discontinuous or invalid joint response")
    delta = q[:, 3]-q[0, 3]
    command = plan["solution_rad"][3]-q[0, 3]
    if not np.isfinite(command) or command == 0:
        raise ValueError("Expected nonzero finite J4 diagnostic")
    projected = delta*np.sign(command)
    tail = delta[t >= t[-1]-1.]
    onset = _first_sustained(t, projected >= 2*25/65535, .2)
    half = _first_sustained(t, projected >= .5*abs(command), .2)
    error = float(np.median(tail)-command)
    return dict(diagnostic="j4_only", command_from_actual_rad=command,
        command_reference_increment_rad=plan["command_reference_delta_rad"][3],
        actual_final_delta_rad=float(np.median(tail)), gain=float(np.median(tail)/command),
        peak_gain=float(projected.max()/abs(command)), two_code_onset_s=onset, half_response_s=half,
        opposite_excursion_rad=float(max(0., -projected.min())),
        endpoint_error_rad=error, endpoint_within_existing_0_001_rad=abs(error) <= .001,
        final_span_rad=float(np.ptp(tail)), observation_duration_s=float(t[-1]),
        other_joint_max_departure_rad=float(np.max(abs((q-q[0])[:, [0, 1, 2, 4, 5, 6]]))),
        execution_authorized=False, safety_verified=False)


def analyze(rows, frames, criteria):
    from alignment.task_motion_metrics import assess_response, assess_hold
    before = next(r for r in rows if r["event"] == "send_requested")
    plan = next(r["plan"] for r in rows if r["event"] == "plan")
    response = [r for r in rows if r["event"] == "response"]
    hold = [r for r in rows if r["event"] == "post_cancel"]
    if not response or not hold:
        raise ValueError("Incomplete trial")
    start, end = before["actual_source_stamp_sec"], response[-1]["actual_source_stamp_sec"]
    samples = [before] + [r for r in response if r["actual_source_stamp_sec"] > start]
    if plan.get("diagnostic") == "j4_only":
        response_result = joint_response(samples, plan, start)
    else:
        response_result = assess_response([r["actual_source_stamp_sec"] for r in samples],
            [r["tcp_xyz_m"] for r in samples], plan["command_delta_m"], criteria)
    output = dict(response=response_result,
        hold=assess_hold([r["actual_source_stamp_sec"] for r in hold],
                        [r["tcp_xyz_m"] for r in hold], criteria), joints=[])
    for joint in range(1, 8):
        tx = [f for f in frames if f["direction"] == "T" and f["can_id"] == joint
              and start <= f["timestamp"] <= end]
        rx = [f for f in frames if f["direction"] == "R" and f["can_id"] == joint+16
              and start <= f["timestamp"] <= end]
        # Omit acceleration/interpolation and the cancellation transition.
        plateau = [f for f in tx if start+3 <= f["timestamp"] <= end-.1]
        if not plateau:
            raise ValueError("Missing target plateau")
        expected = int((plan["solution_rad"][joint-1]+12.5)/25*65535)
        decoded = [decode(f) for f in plateau]
        status = Counter(decode(f)["status"] for f in rx)
        if any(decode(f)["motor_id"] != joint for f in rx):
            raise ValueError("Feedback ID mismatch")
        output["joints"].append(dict(joint=joint, command_cadence=cadence(tx),
            feedback_cadence=cadence(rx), expected_target_code=expected,
            plateau_code_counts=dict(Counter(d["position_code"] for d in decoded)),
            plateau_target_match_fraction=sum(d["position_code"] == expected for d in decoded)/len(decoded),
            decoded_kp_values=sorted(set(d["kp"] for d in decoded)),
            decoded_kd_values=sorted(set(d["kd"] for d in decoded)),
            feedback_status_counts=dict(status)))
    output.update(evidence="SocketCAN TX echo plus RX frames; not firmware target acknowledgment",
                  execution_authorized=False, physical_root_cause_verified=False)
    return output


def main():
    from alignment.task_motion_metrics import TaskMotionCriteria
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--log", type=Path, required=True)
    p.add_argument("--can", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--criteria", type=Path, default=Path("config/magnetic_cube_task_acceptance.yaml"))
    args = p.parse_args()
    rows = [json.loads(line) for line in args.log.read_text().splitlines()]
    frames = [f for line in args.can.read_text().splitlines() if (f := parse_frame(line))]
    result = analyze(rows, frames, TaskMotionCriteria(**yaml.safe_load(args.criteria.read_text())["response"]))
    with args.output.open("x") as stream:
        json.dump(result, stream, indent=2, allow_nan=False)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
