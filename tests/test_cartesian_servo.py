from pathlib import Path

import numpy as np
import yaml

from src.controllers import CartesianServoPolicy, SerialChainKinematics, ServoConfig


URDF_PATH = Path("/home/yjd/openarm_ws/generated/v10_bimanual.urdf")
CONTROLLER_CONFIG = Path(
    "/home/yjd/openarm_ws/src/openarm_ros2/openarm_bringup/config/"
    "v10_controllers/openarm_v10_bimanual_controllers.yaml"
)


def test_right_chain_and_servo_direction() -> None:
    kinematics = SerialChainKinematics.from_urdf_file(URDF_PATH, "right")
    joints = np.radians([-18.58, 4.73, -0.38, 35.75, 41.76, -19.99, -25.50])
    start = kinematics.forward(joints)
    target = start.copy()
    target[2, 3] += 0.002

    policy = CartesianServoPolicy(kinematics, ServoConfig())
    command = policy.compute(joints, target)

    assert command.joint_velocity.shape == (7,)
    assert command.predicted_twist[2] > 0.0
    np.testing.assert_allclose(command.position_error_norm, 0.002, atol=1e-9)


def test_bimanual_servo_controller_configuration() -> None:
    payload = yaml.safe_load(CONTROLLER_CONFIG.read_text(encoding="utf-8"))
    manager = payload["controller_manager"]["ros__parameters"]
    for side in ("left", "right"):
        name = f"{side}_cartesian_servo_controller"
        assert manager[name]["type"] == (
            "joint_trajectory_controller/JointTrajectoryController"
        )
        params = payload[name]["ros__parameters"]
        assert params["command_interfaces"] == ["position", "velocity"]
        assert params["state_interfaces"] == ["position", "velocity"]
        assert params["allow_nonzero_velocity_at_trajectory_end"] is False
