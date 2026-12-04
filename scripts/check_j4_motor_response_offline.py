#!/usr/bin/env python3
"""Inspect recorded J4 CAN response; no socket, ROS or parameter queries."""
import argparse
from collections import Counter
import json
from pathlib import Path

import numpy as np

from analyze_captured_task_trial import parse_frame


def inspect(frames, start, end, *, pmax, vmax, tmax):
    if not np.isfinite([start, end, pmax, vmax, tmax]).all() or end <= start or min(pmax, vmax, tmax) <= 0:
        raise ValueError("Invalid time interval or encoding ranges")
    tx, pairs, received, special = None, [], [], 0
    for frame in frames:
        if not start <= frame["timestamp"] <= end:
            continue
        b = frame["data"]
        if frame["can_id"] not in (4, 20):
            continue
        if len(b) != 8:
            raise ValueError("J4 frame is not eight bytes")
        if frame["can_id"] == 4 and frame["direction"] == "T":
            if b[:7] == bytes([255])*7 and b[7] in (0xfc, 0xfd, 0xfe):
                special += 1
                tx = None
                continue
            tx = dict(stamp=frame["timestamp"],
                q=((b[0] << 8) | b[1])*2*pmax/65535-pmax,
                dq=((b[2] << 4) | (b[3] >> 4))*2*vmax/4095-vmax,
                kp=(((b[3] & 15) << 8) | b[4])*500/4095,
                kd=((b[5] << 4) | (b[6] >> 4))*5/4095,
                ff=(((b[6] & 15) << 8) | b[7])*2*tmax/4095-tmax)
        elif frame["can_id"] == 20 and frame["direction"] == "R":
            if b[0] & 15 != 4:
                raise ValueError("J4 feedback motor ID mismatch")
            rx = dict(q=((b[1] << 8) | b[2])*2*pmax/65535-pmax,
                dq=((b[3] << 4) | (b[4] >> 4))*2*vmax/4095-vmax,
                effort=(((b[4] & 15) << 8) | b[5])*2*tmax/4095-tmax,
                status=b[0] >> 4, mos_raw=b[6], rotor_raw=b[7])
            received.append(rx)
            if tx and 0 <= frame["timestamp"]-tx["stamp"] <= .025:
                estimate = tx["kp"]*(tx["q"]-rx["q"])+tx["kd"]*(tx["dq"]-rx["dq"])+tx["ff"]
                pairs.append([estimate, rx["effort"]])
    if not received or len(pairs) < 2:
        raise ValueError("Insufficient paired command/feedback evidence")
    paired = np.array(pairs)
    difference = paired[:, 1]-paired[:, 0]
    correlation = float(np.corrcoef(paired.T)[0, 1]) if np.min(np.std(paired, axis=0)) > 1e-12 else None
    return dict(feedback_frames=len(received), paired_frames=len(pairs),
        feedback_without_matched_recent_command=len(received)-len(pairs),
        special_control_frames=special,
        status_counts=dict(Counter(r["status"] for r in received)),
        mos_raw_range=[min(r["mos_raw"] for r in received), max(r["mos_raw"] for r in received)],
        rotor_raw_range=[min(r["rotor_raw"] for r in received), max(r["rotor_raw"] for r in received)],
        actual_position_span_rad=float(np.ptp([r["q"] for r in received])),
        reported_effort_range_nm=[float(paired[:, 1].min()), float(paired[:, 1].max())],
        host_pd_d_ff_estimate_range_nm=[float(paired[:, 0].min()), float(paired[:, 0].max())],
        reported_minus_estimate_mae_nm=float(np.mean(abs(difference))),
        reported_minus_estimate_rmse_nm=float(np.sqrt(np.mean(difference**2))),
        effort_correlation=correlation, execution_authorized=False,
        independent_force_measurement=False, mechanical_obstruction_excluded=False)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--case", type=Path, nargs=2, action="append", required=True, metavar=("TRIAL", "CAN"))
    p.add_argument("--encoding-readback", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    args = p.parse_args()
    parameters = json.loads(args.encoding_readback.read_text())["motors"]["4"]
    if any(not parameters[k]["match"] for k in ("CTRL_MODE", "PMAX", "VMAX", "TMAX")):
        raise ValueError("Historical encoding readback did not match software")
    limits = {k:float(parameters[name]["value"]) for k, name in
              (("pmax", "PMAX"), ("vmax", "VMAX"), ("tmax", "TMAX"))}
    cases = {}
    for trial, capture in args.case:
        rows = [json.loads(s) for s in trial.read_text().splitlines()]
        start = next(r["actual_source_stamp_sec"] for r in rows if r["event"] == "send_requested")
        end = [r["actual_source_stamp_sec"] for r in rows if r["event"] == "response"][-1]
        frames = [f for line in capture.read_text().splitlines() if (f := parse_frame(line))]
        cases[str(trial)] = inspect(frames, start, end, **limits)
    report = dict(encoding_source=str(args.encoding_readback), encoding_source_is_historical=True,
                  encoding_limits=limits, cases=cases, new_motor_queries_sent=False)
    with args.output.open("x") as stream:
        json.dump(report, stream, indent=2, allow_nan=False)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
