#!/usr/bin/env python3
"""Offline proposal for one J4-only diagnostic. No ROS/CAN or executor binding."""
import argparse
import json
from pathlib import Path
import sys

import numpy as np
from scipy.spatial.transform import Rotation

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from alignment.probe_contract import joints
from controllers.serial_chain_kinematics import SerialChainKinematics


def review(state, kin, increment_rad=.006):
    if increment_rad not in (-.006, .006):
        raise ValueError("Only one signed 0.006rad J4 diagnostic is reviewed")
    actual, reference = map(joints, (state["q"], state["reference"]))
    if np.max(abs(reference-actual)) > .001:
        raise ValueError("Initial reference/actual gap exceeds joint-only review budget")
    target = reference.copy()
    target[3] += increment_rad
    if np.any(target < kin.lower_bounds+.02) or np.any(target > kin.upper_bounds-.02):
        raise ValueError("Joint target violates margin")
    origin = kin.forward(actual)
    path = [kin.forward(reference+alpha*(target-reference)) for alpha in np.linspace(0, 1, 101)]
    xyz = np.array([p[:3, 3] for p in path])
    rotations = [Rotation.from_matrix(origin[:3, :3].T@p[:3, :3]).magnitude() for p in path]
    distance = float(np.max(np.linalg.norm(xyz-origin[:3, 3], axis=1)))
    angle = float(np.rad2deg(max(rotations)))
    if distance > .006 or angle > 1:
        raise ValueError("Model path exceeds reviewed 6mm/1degree envelope")
    dynamic = state["dynamic"]
    kp = np.array([dynamic[f"openarm_right_joint{i}"]["mit_kp"] for i in range(1, 8)])
    integral = np.array([dynamic[f"openarm_right_joint{i}"]["integral_torque"] for i in range(1, 8)])
    if not np.isfinite(kp).all() or not np.isfinite(integral).all() or np.any(kp < 0):
        raise ValueError("Invalid support telemetry")
    return dict(execution_authorized=False, hardware_test_completed=False,
        source_actual_stamp=state["actual_source_stamp_sec"],
        command_semantics="absolute joint radians: existing reference plus J4-only increment; NOT Cartesian IK",
        intentionally_fixed_orientation=False,
        actual_rad=actual.tolist(), reference_rad=reference.tolist(),
        target_rad=target.tolist(), command_reference_delta_rad=(target-reference).tolist(),
        solution_rad=target.tolist(), origin_xyz_m=origin[:3, 3].tolist(),
        origin_rotation=origin[:3, :3].tolist(), diagnostic="j4_only",
        points=[dict(seconds=0., positions=reference.tolist()),
                dict(seconds=2.5, positions=target.tolist()),
                dict(seconds=20., positions=target.tolist())],
        observation_seconds=8., post_cancel_seconds=10.2,
        model_max_translation_m=distance, model_max_rotation_deg=angle,
        model_endpoint_delta_m=(path[-1][:3, 3]-origin[:3, 3]).tolist(),
        initial_position_pd_nm=(kp*(reference-actual)).tolist(),
        position_pd_change_if_motionless_nm=(kp*(target-reference)).tolist(),
        retained_integral_nm=integral.tolist(),
        cancel_effect="existing JTC measured hold removes kp*(reference-actual); gravity and integral retained; equilibrium NOT guaranteed",
        dynamic_support_and_collision_verified=False,
        warning="Recorded state only; never execute these historical joint positions directly")


def check_isolation(plan, actual):
    delta = joints(actual)-joints(plan["actual_rad"])
    if np.max(abs(delta[[0, 1, 2, 4, 5, 6]])) > .001:
        raise RuntimeError("Non-J4 actual movement exceeds .001rad isolation bound")
    if abs(delta[3]) > .009:
        raise RuntimeError("J4 actual movement exceeds .009rad bound")


def motion_opposes_command(plan, actual):
    direction = np.sign(plan["command_reference_delta_rad"][3])
    return direction*(joints(actual)[3]-plan["actual_rad"][3]) < -2*25/65535


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--log", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--increment-rad", type=float, choices=(-.006, .006), default=.006)
    args = p.parse_args()
    rows = [json.loads(line) for line in args.log.read_text().splitlines()]
    state = [r for r in rows if r["event"] == "post_cancel"][-1]
    kin = SerialChainKinematics.from_urdf_file(
        ROOT / "generated/v10_bimanual_stock_d435_gravity_candidate.urdf", "right")
    result = review(state, kin, args.increment_rad)
    with args.output.open("x") as stream:
        json.dump(result, stream, indent=2, allow_nan=False)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
