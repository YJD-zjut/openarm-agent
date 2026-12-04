from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
import yaml
from scipy.spatial.transform import Rotation

from src.controllers.cartesian_servo import CartesianServoPolicy
from src.controllers.serial_chain_kinematics import SerialChainKinematics
from src.teleop.right_arm_position import RightArmPositionController


@pytest.fixture
def policy():
    config = yaml.safe_load(Path('config/teleop_leader_follower.yaml').read_text())['teleop']
    kin = SerialChainKinematics.from_urdf_file('/home/yjd/openarm_ws/generated/v10_bimanual.urdf', 'right')
    node = SimpleNamespace(create_publisher=lambda *_: None)
    return RightArmPositionController(node, config, kin).policy


def test_recorded_boundary_pose_can_reverse_without_rearming(policy):
    # Read-only joint snapshot after the operator's J4-limit pause. The outward
    # target is synthetic; no complete timestamped joint trace was recorded.
    initial = np.array([-.5262455, .1848249, .7326238, .0249866, .1409552, .3892958, .0749599])
    origin = policy.kinematics.forward(initial)
    target = origin.copy()
    target[:3, 3] += [-.08, -.04, .027]
    old = CartesianServoPolicy(policy.kinematics, policy.config)
    old_q = initial.copy()
    for _ in range(300):
        old_q += old.compute(old_q, target).joint_velocity / 30
        if not policy.kinematics.within_limits(old_q, policy.margin):
            break
    else:
        pytest.fail('regression case must cross a limit with the old unconstrained solver')

    q, velocity = initial.copy(), np.zeros(7)
    for goal in (target, origin):
        for _ in range(300):
            command = policy.compute(q, goal, 1 / 30, velocity)
            assert np.max(np.abs(command.joint_velocity - velocity)) <= policy.acceleration / 30 + 1e-9
            velocity = command.joint_velocity
            q += velocity / 30
            assert policy.kinematics.within_limits(q, policy.margin - 1e-9)
            assert np.max(np.abs(velocity)) <= policy.config.max_joint_speed_radps + 1e-9
    assert q[3] > policy.kinematics.lower_bounds[3] + policy.margin + .001
    assert np.linalg.norm(policy.kinematics.forward(q)[:3, 3] - origin[:3, 3]) < .0015


@pytest.mark.parametrize('side', ['lower', 'upper'])
def test_at_exact_joint_boundary_outward_velocity_is_forbidden(policy, side):
    lower = policy.kinematics.lower_bounds + policy.margin
    upper = policy.kinematics.upper_bounds - policy.margin
    for joint in range(7):
        q = (lower + upper) / 2
        q[joint] = lower[joint] if side == 'lower' else upper[joint]
        impossible_q = q.copy()
        impossible_q[joint] += -.1 if side == 'lower' else .1
        command = policy.compute(q, policy.kinematics.forward(impossible_q))
        if side == 'lower':
            assert command.joint_velocity[joint] >= -1e-10
        else:
            assert command.joint_velocity[joint] <= 1e-10
        assert joint + 1 in policy.limiting_joints


def test_hold_at_limit_does_not_create_unsolicited_posture_motion(policy):
    q = (policy.kinematics.lower_bounds + policy.kinematics.upper_bounds) / 2
    q[3] = policy.kinematics.lower_bounds[3] + policy.margin
    command = policy.compute(q, policy.kinematics.forward(q))
    np.testing.assert_allclose(command.joint_velocity, 0, atol=1e-12)


def test_outside_hard_limit_identifies_joint_and_refuses(policy):
    q = (policy.kinematics.lower_bounds + policy.kinematics.upper_bounds) / 2
    q[3] = policy.kinematics.lower_bounds[3] - .001
    with pytest.raises(RuntimeError, match='J4=.*allowed='):
        policy.compute(q, policy.kinematics.forward(q))


def test_soft_margin_start_holds_and_allows_only_inward_motion(policy):
    q = np.array([-.02575, .02995, .8444, .01011, -.94625, .00744, .02956])
    origin = policy.kinematics.forward(q)
    hold = policy.compute(q, origin)
    np.testing.assert_allclose(hold.joint_velocity, 0, atol=1e-12)
    outward_q = q.copy()
    outward_q[3] -= .1
    outward = policy.compute(q, policy.kinematics.forward(outward_q))
    assert outward.joint_velocity[3] >= -1e-10
    inward_q = q.copy()
    inward_q[3] += .15
    inward = policy.compute(q, policy.kinematics.forward(inward_q))
    assert inward.joint_velocity[3] > 0


def test_orientation_weight_improves_rotation_tracking_without_translation_goal(policy):
    q = (policy.kinematics.lower_bounds + policy.kinematics.upper_bounds) / 2
    pose = policy.kinematics.forward(q)
    target = pose.copy()
    target[:3, :3] = Rotation.from_euler('z', .08).as_matrix() @ pose[:3, :3]
    weighted = policy.compute(q, target)
    from src.controllers.joint_limited_servo import JointLimitedServoPolicy
    plain = JointLimitedServoPolicy(policy.kinematics, policy.config, policy.margin,
                                   policy.influence, policy.acceleration, angular_task_weight=1.0)
    unweighted = plain.compute(q, target)
    assert abs(weighted.predicted_twist[5]) >= abs(unweighted.predicted_twist[5]) - 1e-7
