#!/usr/bin/env python3
"""Re-evaluate saved motion evidence; no ROS nodes, controllers or CAN access."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

import numpy as np
import yaml

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"src"))
from alignment.task_motion_metrics import TaskMotionCriteria,assess_response,assess_hold
from controllers.serial_chain_kinematics import SerialChainKinematics


def distinct_actual(rows):
    result=[]
    for row in rows:
        if result and row["actual_source_stamp_sec"]==result[-1]["actual_source_stamp_sec"]:
            if row["q"]!=result[-1]["q"]: raise ValueError("Inconsistent repeated actual timestamp")
            continue
        result.append(row)
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--config",type=Path,default=ROOT/"config/magnetic_cube_task_acceptance.yaml")
    p.add_argument("--output",type=Path,required=True)
    args=p.parse_args()
    if args.output.exists(): p.error("Choose a new report; original evidence is never overwritten")
    cfg=yaml.safe_load(args.config.read_text())
    if cfg.get("execution_authorized") is not False: p.error("Offline-only configuration required")
    criteria=TaskMotionCriteria(**cfg["response"])
    model=ROOT/"generated/v10_bimanual_stock_d435_gravity_candidate.urdf"
    kin=SerialChainKinematics.from_urdf_file(model,"right")
    source=ROOT/"logs/20261020_codec_discrete_xy_02"
    trace=json.loads((source/"jtc_response_trace.json").read_text())
    event=json.loads((source/"discrete_tracking.json").read_text())[0]
    t=[r["ros_timestamp"] for r in trace]
    xyz=[kin.forward(r["actual_rad"])[:3,3] for r in trace]
    before=np.array(event["before"]["q"])
    sent=np.array(event["joint_command_rad"])
    ik=np.array(event["predicted_actual_joints_rad"])
    sent_delta=kin.forward(sent)[:3,3]-kin.forward(before)[:3,3]
    command_j4=sent[3]-event["command_start_rad"][3]
    actual_j4=event["after"]["q"][3]-before[3]
    cancel_path=ROOT/"logs/20261020_supported_cancel_physical_03.jsonl"
    rows=[json.loads(line) for line in cancel_path.read_text().splitlines()]
    hold=distinct_actual([r for r in rows if r["event"]=="hold_feedback"])
    later_path=ROOT/"logs/20261020_supported_cancel_attempt03_after_readonly.json"
    later=json.loads(later_path.read_text())["samples"]
    report=dict(offline_only=True,execution_authorized=False,safety_verified=False,
        physical_kinematics_verified=False,
        config_sha256=hashlib.sha256(args.config.read_bytes()).hexdigest(),
        metrics_sha256=hashlib.sha256((ROOT/"src/alignment/task_motion_metrics.py").read_bytes()).hexdigest(),
        evaluator_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        model_sha256=hashlib.sha256(model.read_bytes()).hexdigest(),
        historical_trial=dict(
            target_semantics="legacy_reference_offset_not_repaired_endpoint",
            legacy_endpoint_bias_m=float(np.linalg.norm(kin.forward(sent)[:3,3]-kin.forward(ik)[:3,3])),
            recorded_after_delta_m=(kin.forward(event["after"]["q"])[:3,3]-kin.forward(before)[:3,3]).tolist(),
            response_statistic="last_one_second_median_relative_to_first_trace_actual",
            time_origin="first_actual_trace_sample; not independently measured command onset",
            against_intended_2mm=assess_response(t,xyz,[.002,0,0],criteria),
            against_sent_endpoint=assess_response(t,xyz,sent_delta,criteria),
            j4_command_delta_rad=float(command_j4),j4_actual_delta_rad=float(actual_j4),
            j4_response_gain=float(actual_j4/command_j4),
            repaired_command_response_tested=False),
        canceled_hold_segment=assess_hold([r["actual_source_stamp_sec"] for r in hold],
            [r["tcp_xyz_m"] for r in hold],criteria),
        later_separate_segment=assess_hold([r["ros_timestamp"] for r in later],
            [kin.forward(r["actual_rad"])[:3,3] for r in later],criteria),
        recording_gap_s=float(later[0]["ros_timestamp"]-hold[-1]["actual_source_stamp_sec"]),
        complete_handoff_hold_verified=False,
        act_streaming_ready=False,
        warning="Task-performance signal metrics do not authorize movement or certify a physical safety stop")
    with args.output.open("x") as stream: json.dump(report,stream,indent=2,allow_nan=False)
    print(json.dumps(report,indent=2))


if __name__=="__main__": main()
