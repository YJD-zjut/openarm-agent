import importlib.util
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "prepare_stock_gripper_gravity_urdf.py"
spec = importlib.util.spec_from_file_location("stock_gravity_urdf", SCRIPT)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


def make_robot():
    return ET.fromstring("""
    <robot>
      <link name="openarm_left_hand"><inertial><origin xyz="0 0 0"/><mass value="0.572"/></inertial></link>
      <link name="openarm_right_hand"><inertial><origin xyz="0 0 0"/><mass value="0.572"/></inertial></link>
      <joint name="openarm_right_hand_tcp_joint"><origin xyz="0 0 0.067"/></joint>
    </robot>
    """)


def test_right_only_preserves_left_and_tcp():
    robot = make_robot()
    module.set_stock_hand_inertials(robot, ("right",))
    assert robot.find("./link[@name='openarm_left_hand']/inertial/mass").get("value") == "0.572"
    assert float(robot.find("./link[@name='openarm_right_hand']/inertial/mass").get("value")) == pytest.approx(0.422050906866)
    assert robot.find("./joint[@name='openarm_right_hand_tcp_joint']/origin").get("xyz") == "0 0 0.067"


def test_both_arms_update_only_hand_inertials():
    robot = make_robot()
    module.set_stock_hand_inertials(robot, ("left", "right"))
    for side in ("left", "right"):
        link = robot.find(f"./link[@name='openarm_{side}_hand']")
        assert float(link.find("./inertial/mass").get("value")) == pytest.approx(0.422050906866)
        assert link.find("./inertial/origin").get("xyz") == "0.001101597 0.001658568 0.031189636"
    assert robot.find("./joint[@name='openarm_right_hand_tcp_joint']/origin").get("xyz") == "0 0 0.067"
