#!/usr/bin/env python3
from __future__ import annotations

import argparse
from datetime import datetime
from pathlib import Path
import time

import yaml

try:
    import openarm_can as oa
except ImportError as exc:
    raise SystemExit("Failed to import openarm_can. Source/activate openarm_ws first.") from exc


ARM_MOTOR_TYPES = [
    oa.MotorType.DM8009,
    oa.MotorType.DM8009,
    oa.MotorType.DM4340,
    oa.MotorType.DM4340,
    oa.MotorType.DM4310,
    oa.MotorType.DM4310,
    oa.MotorType.DM4310,
]
ARM_SEND_IDS = [0x01, 0x02, 0x03, 0x04, 0x05, 0x06, 0x07]
ARM_RECV_IDS = [0x11, 0x12, 0x13, 0x14, 0x15, 0x16, 0x17]
GRIPPER_SEND_ID = 0x08
GRIPPER_RECV_ID = 0x18


def load_yaml(path: Path) -> dict:
    if not path.exists():
        return {"teaching_points": {"points": {}}}
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {"teaching_points": {"points": {}}}


def read_once(can_port: str) -> tuple[dict[str, float], dict[str, float], float | None]:
    openarm = oa.OpenArm(can_port, True)
    try:
        openarm.init_arm_motors(ARM_MOTOR_TYPES, ARM_SEND_IDS, ARM_RECV_IDS)
        openarm.init_gripper_motor(oa.MotorType.DM4310, GRIPPER_SEND_ID, GRIPPER_RECV_ID)
        openarm.set_callback_mode_all(oa.CallbackMode.STATE)
        openarm.enable_all()
        time.sleep(0.1)
        openarm.refresh_all()
        openarm.recv_all()
        motors = openarm.get_arm().get_motors()
        joints_rad = {f"joint_{idx + 1}": float(motor.get_position()) for idx, motor in enumerate(motors)}
        joints_deg = {
            name: round(value * 180.0 / 3.141592653589793, 3)
            for name, value in joints_rad.items()
        }
        gripper_motors = openarm.get_gripper().get_motors()
        gripper_rad = float(gripper_motors[0].get_position()) if gripper_motors else None
        return joints_rad, joints_deg, gripper_rad
    finally:
        try:
            # Do not call disable_all here; this script may be run while gravity compensation is holding state.
            openarm.recv_all()
        except Exception:
            pass


def main() -> int:
    parser = argparse.ArgumentParser(description="Record one OpenArm teaching point from CAN.")
    parser.add_argument("--name", required=True)
    parser.add_argument("--can-port", default="can0")
    parser.add_argument("--arm-side", default="right_arm", choices=["right_arm", "left_arm"])
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("/home/yjd/openarm_skill_graph_demo/config/teaching_points.yaml"),
    )
    args = parser.parse_args()

    joints_rad, joints_deg, gripper_rad = read_once(args.can_port)
    payload = load_yaml(args.output)
    teaching = payload.setdefault("teaching_points", {})
    teaching["arm_side"] = args.arm_side
    teaching["can_port"] = args.can_port
    teaching["recorded_at"] = datetime.now().isoformat(timespec="seconds")
    points = teaching.setdefault("points", {})
    points[args.name] = {
        "joints_rad": joints_rad,
        "joints_deg": joints_deg,
        "gripper_rad": gripper_rad,
        "recorded_at": datetime.now().isoformat(timespec="seconds"),
    }
    args.output.write_text(yaml.safe_dump(payload, allow_unicode=True, sort_keys=False), encoding="utf-8")
    print(f"Saved current {args.arm_side} CAN joints as '{args.name}' in {args.output}")
    print("joints_deg:", joints_deg)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
