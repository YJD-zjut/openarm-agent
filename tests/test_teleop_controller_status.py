import pytest

from src.teleop.controller_status import find_active_right_trajectory_controller


def test_controller_status_selects_active_controller_with_ansi_colors():
    status = (
        "\x1b[96mright_joint_trajectory_controller\x1b[0m "
        "joint_trajectory_controller/JointTrajectoryController  \x1b[96minactive\x1b[0m\n"
        "\x1b[92mright_cartesian_servo_controller\x1b[0m "
        "joint_trajectory_controller/JointTrajectoryController  \x1b[92mactive\x1b[0m\n"
    )
    assert find_active_right_trajectory_controller(status) == "right_cartesian_servo_controller"


def test_controller_status_requires_exactly_one_active_controller():
    with pytest.raises(RuntimeError, match="found none"):
        find_active_right_trajectory_controller("right_joint_trajectory_controller inactive")

    with pytest.raises(RuntimeError, match="right_joint_trajectory_controller"):
        find_active_right_trajectory_controller(
            "right_joint_trajectory_controller active\nright_cartesian_servo_controller active"
        )
