#!/usr/bin/env python3
"""Generate a gravity-only URDF for stock grippers without wrist payloads."""

from __future__ import annotations

import argparse
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path


XACRO = Path("/home/yjd/openarm_ws/src/openarm_description/urdf/robot/v10.urdf.xacro")
DEFAULT_OUTPUT = Path(__file__).resolve().parents[1] / "generated" / "v10_bimanual_stock_right_gravity.urdf"

# The KDL chain ends at openarm_right_hand, so its finger branches must be
# folded into that link. These values use the original OpenArm hand/finger
# inertials with the fingers at their neutral joint positions.
HAND_MASS_KG = 0.35
FINGER_MASS_KG = 0.03602545343277134
HAND_COM_M = (0.0, 0.002, 0.03)
FINGER_COM_X_M = 0.0064528
FINGER_COM_Z_M = 0.015 + 0.0219685


def stock_hand_aggregate() -> tuple[float, tuple[float, float, float]]:
    mass = HAND_MASS_KG + 2.0 * FINGER_MASS_KG
    center = (
        2.0 * FINGER_MASS_KG * FINGER_COM_X_M / mass,
        HAND_MASS_KG * HAND_COM_M[1] / mass,
        (HAND_MASS_KG * HAND_COM_M[2] + 2.0 * FINGER_MASS_KG * FINGER_COM_Z_M) / mass,
    )
    return mass, center


def set_stock_hand_inertials(root: ET.Element, sides: tuple[str, ...]) -> None:
    mass, center = stock_hand_aggregate()
    for side in sides:
        name = f"openarm_{side}_hand"
        hand = next((link for link in root.findall("link") if link.get("name") == name), None)
        if hand is None:
            raise RuntimeError(f"{name} is missing from the generated URDF")
        inertial = hand.find("inertial")
        if inertial is None or inertial.find("mass") is None or inertial.find("origin") is None:
            raise RuntimeError(f"{name} inertial is incomplete")
        inertial.find("mass").set("value", f"{mass:.12f}")
        inertial.find("origin").set("xyz", " ".join(f"{value:.9f}" for value in center))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument(
        "--both-arms", action="store_true",
        help="Also replace the left hand inertial for bimanual bringup",
    )
    args = parser.parse_args()

    xml = subprocess.check_output(["xacro", str(XACRO), "bimanual:=true"], text=True)
    root = ET.fromstring(xml)
    sides = ("left", "right") if args.both_arms else ("right",)
    set_stock_hand_inertials(root, sides)

    output = args.output.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    ET.ElementTree(root).write(output, encoding="unicode", xml_declaration=True)
    print(f"urdf={output}")
    mass, center = stock_hand_aggregate()
    print(f"stock_hands={list(sides)} mass_kg={mass:.6f} center_m={[round(value, 6) for value in center]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
