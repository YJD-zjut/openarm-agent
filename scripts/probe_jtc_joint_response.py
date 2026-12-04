#!/usr/bin/env python3
"""Small, collision-checked JTC response probe with plateau observations."""

import argparse
import json
import math
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

import rclpy
from check_moveit_state_validity import StateValidityProbe
from execute_saved_joint_plan import SavedPlanExecutor
from controllers.arrival_check import assess_arrival
from controllers.serial_chain_kinematics import SerialChainKinematics
from control_msgs.msg import DynamicJointState


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--joint", type=int, choices=range(1, 8), required=True)
    parser.add_argument("--offsets-rad", type=float, nargs="+", required=True)
    parser.add_argument("--ramp-sec", type=float, default=8)
    parser.add_argument("--hold-sec", type=float, default=10)
    parser.add_argument("--output-prefix", type=Path, required=True)
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args()
    if (not args.offsets_rad or args.offsets_rad[-1] != 0 or
        any(not math.isfinite(v) or abs(v) > .1 for v in args.offsets_rad) or
        not 6 <= args.ramp_sec <= 20 or not 5 <= args.hold_sec <= 30):
        parser.error("Require bounded offsets ending at zero and slow ramp/hold times")
    rclpy.init()
    log = args.output_prefix.with_name(args.output_prefix.name + "_execution.json")
    node = SavedPlanExecutor(log if args.execute else None)
    probe = StateValidityProbe("right")
    extra = []
    def on_dynamic(msg):
        values = {}
        for name, interfaces in zip(msg.joint_names, msg.interface_values):
            if name.startswith("openarm_right_joint"):
                values[name] = dict(zip(interfaces.interface_names, interfaces.values))
        extra.append({"t_sec": time.monotonic() - node.log_start, "joints": values})
    node.create_subscription(DynamicJointState, "/dynamic_joint_states", on_dynamic, 10)
    try:
        node.await_state()
        deadline = time.monotonic() + 3
        while node.reference is None and time.monotonic() < deadline:
            rclpy.spin_once(node, timeout_sec=.05)
        if node.reference is None:
            raise RuntimeError("No controller reference")
        start, baseline = list(node.positions), list(node.reference)
        kin = SerialChainKinematics.from_urdf_file("/home/yjd/openarm_ws/generated/v10_bimanual.urdf", "right")
        if not probe.client.wait_for_service(timeout_sec=8):
            raise RuntimeError("No collision validation service")
        probe.wait_for_current()
        points = [{"positions_rad": start, "time_from_start_sec": 0.0}]
        plateaus = []
        previous = start
        t = 0.0
        for offset in args.offsets_rad:
            target = list(baseline)
            target[args.joint - 1] += offset
            if max(abs(a-b) for a,b in zip(target, start)) > .11:
                raise RuntimeError("Probe exceeds joint envelope")
            for i in range(1, 31):
                q = [a+(b-a)*i/30 for a,b in zip(previous, target)]
                xyz = kin.forward(q)[:3, 3]
                if not kin.within_limits(q, .01) or xyz[2] < .08 or xyz[0] > .01:
                    raise RuntimeError("Probe exceeds rear low-posture workspace")
                if not probe.check(q).valid:
                    raise RuntimeError("Probe collision")
                points.append({"positions_rad": q, "time_from_start_sec": t + args.ramp_sec*i/30})
            t += args.ramp_sec
            plateaus.append({"offset_rad": offset, "start_sec": t, "end_sec": t+args.hold_sec})
            t += args.hold_sec
            points.append({"positions_rad": target, "time_from_start_sec": t})
            previous = target
        xyz = kin.forward(baseline)[:3, 3].tolist()
        plan = {"arm_side": "right", "plan_only": True,
                "joint_names": [f"openarm_right_joint{i}" for i in range(1,8)],
                "target_link": "openarm_right_hand_tcp", "target_xyz_m": xyz,
                "target_provenance": "Joint-space probe FK endpoint",
                "points": points, "plateaus": plateaus, "joint": args.joint}
        args.output_prefix.parent.mkdir(parents=True, exist_ok=True)
        path = args.output_prefix.with_name(args.output_prefix.name + "_plan.json")
        path.write_text(json.dumps(plan, indent=2) + "\n")
        print(f"Validated probe, {t:.1f}s, saved {path}; execute={args.execute}", flush=True)
        if args.execute:
            node.execute(plan, t, lambda actual: assess_arrival(kin, baseline, actual, xyz))
    finally:
        node.write_log()
        if args.execute:
            args.output_prefix.with_name(args.output_prefix.name + "_interfaces.json").write_text(json.dumps(extra) + "\n")
        probe.destroy_node()
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()
