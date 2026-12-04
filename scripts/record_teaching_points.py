#!/usr/bin/env python3
from __future__ import annotations

import argparse
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
import sys
import time

import yaml

try:
    import openarm_can as oa
except ImportError as exc:  # pragma: no cover - hardware-side import
    raise SystemExit(
        "Failed to import openarm_can. Run this from an environment where the OpenArm CAN "
        "Python bindings are available."
    ) from exc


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
ARM_JOINT_NAMES = [f"joint_{i}" for i in range(1, 8)]


@dataclass
class PointRecord:
    name: str
    joints_rad: dict[str, float]
    joints_deg: dict[str, float]
    gripper_rad: float | None
    recorded_at: str


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Record OpenArm teaching points from live joint states. "
            "Run this as the only process connected to the target CAN interface."
        )
    )
    parser.add_argument("--can-port", default="can0", help="Target CAN interface, e.g. can0.")
    parser.add_argument("--arm-side", default="right_arm", choices=["right_arm", "left_arm"])
    parser.add_argument(
        "--output",
        default="/home/yjd/openarm_skill_graph_demo/config/teaching_points.yaml",
        help="Output YAML file path.",
    )
    parser.add_argument("--poll-sleep", type=float, default=0.05, help="Polling sleep in seconds.")
    return parser.parse_args()


def init_openarm(can_port: str):
    openarm = oa.OpenArm(can_port, True)
    openarm.init_arm_motors(ARM_MOTOR_TYPES, ARM_SEND_IDS, ARM_RECV_IDS)
    openarm.init_gripper_motor(oa.MotorType.DM4310, GRIPPER_SEND_ID, GRIPPER_RECV_ID)
    openarm.set_callback_mode_all(oa.CallbackMode.STATE)
    openarm.enable_all()
    time.sleep(0.1)
    openarm.recv_all()
    return openarm


def read_joint_state(openarm) -> tuple[dict[str, float], dict[str, float], float | None]:
    openarm.refresh_all()
    openarm.recv_all()

    motors = openarm.get_arm().get_motors()
    joints_rad = {name: float(motors[idx].get_position()) for idx, name in enumerate(ARM_JOINT_NAMES)}
    joints_deg = {name: round(value * 180.0 / 3.141592653589793, 3) for name, value in joints_rad.items()}

    gripper_motors = openarm.get_gripper().get_motors()
    gripper_rad = float(gripper_motors[0].get_position()) if gripper_motors else None
    return joints_rad, joints_deg, gripper_rad


def print_joint_state(joints_deg: dict[str, float], gripper_rad: float | None) -> None:
    print("")
    for joint_name in ARM_JOINT_NAMES:
        print(f"{joint_name:>8}: {joints_deg[joint_name]:>8.3f} deg")
    if gripper_rad is not None:
        print(f"{'gripper':>8}: {gripper_rad:>8.4f} rad")
    print("")


def save_yaml(output_path: Path, arm_side: str, can_port: str, points: dict[str, PointRecord]) -> None:
    payload = {
        "teaching_points": {
            "arm_side": arm_side,
            "can_port": can_port,
            "recorded_at": datetime.now().isoformat(timespec="seconds"),
            "points": {
                name: {
                    "joints_rad": record.joints_rad,
                    "joints_deg": record.joints_deg,
                    "gripper_rad": record.gripper_rad,
                    "recorded_at": record.recorded_at,
                }
                for name, record in points.items()
            },
        }
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(yaml.safe_dump(payload, allow_unicode=True, sort_keys=False), encoding="utf-8")


def main() -> int:
    args = parse_args()
    output_path = Path(args.output)

    print("Teaching point recorder")
    print(f"CAN port : {args.can_port}")
    print(f"Arm side : {args.arm_side}")
    print(f"Output   : {output_path}")
    print("")
    print("Commands:")
    print("  p : print current joint state")
    print("  a : save current state as approach")
    print("  g : save current state as grasp")
    print("  l : save current state as lift")
    print("  s : save YAML now")
    print("  q : save and quit")
    print("")
    print("Run this script as the only process on the selected CAN interface.")

    openarm = init_openarm(args.can_port)
    points: dict[str, PointRecord] = {}

    try:
        while True:
            cmd = input("[p/a/g/l/s/q] > ").strip().lower()
            if cmd not in {"p", "a", "g", "l", "s", "q"}:
                print("Unknown command.")
                continue

            if cmd in {"p", "a", "g", "l"}:
                joints_rad, joints_deg, gripper_rad = read_joint_state(openarm)
                print_joint_state(joints_deg, gripper_rad)

            if cmd == "p":
                continue

            if cmd in {"a", "g", "l"}:
                label_map = {"a": "approach", "g": "grasp", "l": "lift"}
                point_name = label_map[cmd]
                points[point_name] = PointRecord(
                    name=point_name,
                    joints_rad=joints_rad,
                    joints_deg=joints_deg,
                    gripper_rad=gripper_rad,
                    recorded_at=datetime.now().isoformat(timespec="seconds"),
                )
                print(f"Saved point '{point_name}'.")
                continue

            if cmd == "s":
                save_yaml(output_path, args.arm_side, args.can_port, points)
                print(f"Wrote {output_path}")
                continue

            if cmd == "q":
                save_yaml(output_path, args.arm_side, args.can_port, points)
                print(f"Wrote {output_path}")
                return 0
    except KeyboardInterrupt:
        print("\nInterrupted.")
        save_yaml(output_path, args.arm_side, args.can_port, points)
        print(f"Wrote {output_path}")
        return 0
    finally:
        try:
            openarm.disable_all()
            openarm.recv_all()
        except Exception:
            pass


if __name__ == "__main__":
    raise SystemExit(main())
