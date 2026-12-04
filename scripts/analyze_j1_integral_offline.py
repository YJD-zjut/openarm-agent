#!/usr/bin/env python3
"""Read-only sampled-log consistency check, NOT a plant or exact RT replay."""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np


def nominal_rate(error, target_speed, torque):
    if not np.isfinite([error,target_speed,torque]).all():
        raise ValueError("Nonfinite integral input")
    if target_speed > .03 or abs(error) > .08 or abs(error) <= .0015:
        return 0.
    rate = float(np.clip(12.*error,-.4,.4))
    return 0. if abs(torque) >= 1.5 and torque*rate > 0 else rate


def analyze(payload):
    rows = []
    skipped = 0
    for sample in payload["samples"]:
        dynamic = sample.get("dynamic",{}).get("openarm_right_joint1",{})
        ages = [sample.get("dynamic_age_sec"),sample.get("dynamic_source_age_sec")]
        if (not all(k in dynamic for k in ("position","integral_torque")) or
                any(x is None or not np.isfinite(x) or not 0 <= x <= .25 for x in ages)):
            skipped += 1
            continue
        t = sample["dynamic_ros_timestamp"]
        row = dict(t=t,reference=sample["reference_rad"][0],q=dynamic["position"],
                   torque=dynamic["integral_torque"])
        if not np.isfinite(list(row.values())).all():
            raise ValueError("Nonfinite recorded state")
        if rows and t == rows[-1]["t"]:
            continue
        if rows and (t < rows[-1]["t"] or t-rows[-1]["t"] > .25):
            raise ValueError("Dynamic feedback discontinuity")
        rows.append(row)
    if len(rows) < 3:
        raise ValueError("Insufficient fresh compensation records")
    residuals = []
    opposing = []
    runs = []
    run_start = None
    for a,b in zip(rows,rows[1:]):
        dt = b["t"]-a["t"]
        speed = abs(b["reference"]-a["reference"])/dt
        ea,eb = a["reference"]-a["q"],b["reference"]-b["q"]
        expected = .5*(nominal_rate(ea,speed,a["torque"])+nominal_rate(eb,speed,b["torque"]))
        measured = (b["torque"]-a["torque"])/dt
        residuals.append(measured-expected)
        opposite = eb*b["torque"] < 0
        if opposite and run_start is None: run_start = a["t"]
        if not opposite and run_start is not None:
            runs.append(b["t"]-run_start)
            run_start = None
        opposing.append(opposite)
    if run_start is not None: runs.append(rows[-1]["t"]-run_start)
    return {"fresh_rows":len(rows),"missing_or_stale_rows":skipped,
            "duration_sec":rows[-1]["t"]-rows[0]["t"],
            "reference_range_rad":float(np.ptp([r["reference"] for r in rows])),
            "integral_first_last_nm":[rows[0]["torque"],rows[-1]["torque"]],
            "opposite_error_integral_sample_fraction":float(np.mean(opposing)),
            "longest_observed_opposite_sign_run_sec":max(runs,default=0.),
            "sampled_rate_residual_rmse_nm_per_sec":float(np.sqrt(np.mean(np.square(residuals)))),
            "sampled_rate_residual_max_nm_per_sec":float(max(abs(np.array(residuals)))),
            "note":"Trapezoidal sampled-rate comparison; not exact RT replay. Reference/dynamic timestamps differ; opposing signs can support residual load."}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("inputs",type=Path,nargs="+")
    p.add_argument("--output",type=Path,required=True)
    args = p.parse_args()
    header = Path("/home/yjd/openarm_ws/src/openarm_ros2/openarm_hardware/include/openarm_hardware/position_integral.hpp")
    result = {"offline_only":True,"plant_validated":False,
              "assumed_nominal_j1":{"gain":12,"limit_nm":1.5,"slew_nm_per_sec":.4,
                                   "deadband_rad":.0015,"max_error_rad":.08,"max_target_speed":.03},
              "current_header_sha256":hashlib.sha256(header.read_bytes()).hexdigest(),
              "records":{str(f):analyze(json.loads(f.read_text())) for f in args.inputs}}
    with args.output.open("x") as out:
        json.dump(result,out,indent=2)
    print(json.dumps(result,indent=2))


if __name__ == "__main__":
    main()
