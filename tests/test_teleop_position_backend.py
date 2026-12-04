from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
import yaml

from src.controllers.serial_chain_kinematics import SerialChainKinematics
from src.teleop import right_arm_position as backend
from src.teleop.right_arm_velocity import RightArmVelocityController


@pytest.fixture
def rig(monkeypatch):
    cfg = yaml.safe_load(Path('config/teleop_leader_follower.yaml').read_text())['teleop']
    kin = SerialChainKinematics.from_urdf_file('/home/yjd/openarm_ws/generated/v10_bimanual.urdf', 'right')
    q = np.radians([-18.58, 4.73, -0.38, 35.75, 41.76, -19.99, -25.50])
    clock = [10.0]
    monkeypatch.setattr(backend.time, 'monotonic', lambda: clock[0])
    sent, switches = [], []
    active = ['right_joint_trajectory_controller']
    node = SimpleNamespace(right=SimpleNamespace(joint_positions=q.copy(), received_monotonic=10.0))
    node.create_publisher = lambda *_: SimpleNamespace(publish=lambda m: sent.append(np.array(m.data)))
    monkeypatch.setattr(backend, 'run_control_command', lambda _: f'{active[0]} type active')
    monkeypatch.setattr(backend, 'ensure_controller_loaded', lambda _: None)
    def switch(old, new):
        assert active[0] == old
        switches.append((old, new))
        active[0] = new
    monkeypatch.setattr(backend, 'switch_controllers', switch)
    servo = backend.RightArmPositionController(node, cfg, kin)
    monkeypatch.setattr(servo.link_guard, 'check', lambda: None)
    return SimpleNamespace(servo=servo, node=node, clock=clock, q=q, kin=kin, sent=sent, switches=switches, active=active)


def tick(rig, target, actual=None):
    rig.clock[0] += 1 / 30
    rig.node.right.received_monotonic = rig.clock[0]
    if actual is not None:
        rig.node.right.joint_positions = actual.copy()
    return rig.servo.publish(rig.node.right.joint_positions, target)


def test_continuous_position_targets_converge_without_resetting_to_feedback(rig):
    target = rig.kin.forward(rig.q)
    rig.servo.enable(rig.q, target)
    np.testing.assert_allclose(rig.sent[-1], rig.q)
    target[2, 3] += .01
    for _ in range(250):
        actual = rig.node.right.joint_positions + .25 * (rig.sent[-1] - rig.node.right.joint_positions)
        tick(rig, target, actual)
    assert np.linalg.norm(rig.kin.forward(rig.sent[-1])[:3, 3] - target[:3, 3]) < .0015
    assert max(np.max(np.abs(b - a)) for a, b in zip(rig.sent, rig.sent[1:])) <= (
        rig.servo.cfg["servo_max_joint_speed_radps"] / 30 + 1e-10
    )
    rig.servo.disable()
    assert not rig.servo.active
    assert rig.active[0] == 'right_joint_trajectory_controller'


def test_stalled_arm_is_blocked_instead_of_accumulating_unbounded_targets(rig):
    target = rig.kin.forward(rig.q)
    rig.servo.enable(rig.q, target)
    target[2, 3] += .15
    with pytest.raises(RuntimeError, match='stalled'):
        for _ in range(300):
            tick(rig, target)
    for command in rig.sent:
        assert np.max(np.abs(command - rig.q)) <= rig.servo.cfg["joint_delta_limit_rad"] + 1e-10
        assert (
            np.linalg.norm(rig.kin.forward(command)[:3, 3] - rig.kin.forward(rig.q)[:3, 3])
            <= rig.servo.cfg["servo_max_command_lead_m"] + 1e-10
        )


def test_stale_feedback_and_delayed_loop_cannot_send_motion(rig):
    target = rig.kin.forward(rig.q)
    rig.servo.enable(rig.q, target)
    before = len(rig.sent)
    rig.clock[0] += 1
    with pytest.raises(RuntimeError, match='stale'):
        rig.servo.publish(rig.q, target)
    rig.node.right.received_monotonic = rig.clock[0]
    with pytest.raises(RuntimeError, match='deadline'):
        rig.servo.publish(rig.q, target)
    assert len(rig.sent) == before


def test_restore_failure_retains_responsibility_and_can_retry(rig, monkeypatch):
    rig.servo.enable(rig.q, rig.kin.forward(rig.q))
    original = backend.switch_controllers
    monkeypatch.setattr(backend, 'switch_controllers', lambda *_: (_ for _ in ()).throw(RuntimeError('failed')))
    with pytest.raises(RuntimeError, match='failed'):
        rig.servo.disable()
    assert rig.servo.active
    monkeypatch.setattr(backend, 'switch_controllers', original)
    rig.servo.disable()
    assert not rig.servo.active


def test_nan_input_and_joint_limit_cannot_reach_publisher(rig):
    target = rig.kin.forward(rig.q)
    rig.servo.enable(rig.q, target)
    before = len(rig.sent)
    with pytest.raises(RuntimeError, match='finite'):
        tick(rig, target, np.full(7, np.nan))
    assert len(rig.sent) == before
    rig.node.right.joint_positions = rig.q.copy()
    rig.servo.commanded_joints[0] = rig.kin.upper_bounds[0] + .001
    with pytest.raises(RuntimeError, match='joint limit'):
        tick(rig, target)
    assert len(rig.sent) == before


def test_velocity_backend_refuses_before_any_controller_switch():
    with pytest.raises(RuntimeError, match='incompatible'):
        RightArmVelocityController.enable(SimpleNamespace(), np.zeros(7), np.eye(4))


def test_bus_failure_blocks_enable_and_future_commands(rig, monkeypatch):
    def fault():
        raise RuntimeError('leader CAN can1 link fault')
    monkeypatch.setattr(rig.servo.link_guard, 'check', fault)
    with pytest.raises(RuntimeError, match='link fault'):
        rig.servo.enable(rig.q, rig.kin.forward(rig.q))
    assert not rig.switches and not rig.sent
    monkeypatch.setattr(rig.servo.link_guard, 'check', lambda: None)
    rig.servo.enable(rig.q, rig.kin.forward(rig.q))
    before = len(rig.sent)
    monkeypatch.setattr(rig.servo.link_guard, 'check', fault)
    with pytest.raises(RuntimeError, match='link fault'):
        tick(rig, rig.kin.forward(rig.q))
    assert len(rig.sent) == before
    rig.servo.disable()
    assert not rig.servo.active


def test_temporary_feedback_lag_slows_then_recovers_without_reenable(rig):
    target = rig.kin.forward(rig.q)
    rig.servo.enable(rig.q, target)
    target[2, 3] += .035
    scales = []
    for _ in range(65):
        tick(rig, target)
        scales.append(rig.servo.speed_scale)
    assert min(scales) < .9
    assert rig.servo.active
    for _ in range(400):
        actual = rig.node.right.joint_positions + .15 * (rig.sent[-1] - rig.node.right.joint_positions)
        tick(rig, target, actual)
        lead = np.linalg.norm(rig.servo.command_pose()[:3, 3] - rig.kin.forward(actual)[:3, 3])
        assert lead <= rig.servo.cfg["servo_max_command_lead_m"] + 1e-10
        assert np.max(np.abs(rig.sent[-1] - actual)) <= rig.servo.cfg["joint_delta_limit_rad"] + 1e-10
    assert np.linalg.norm(rig.servo.command_pose()[:3, 3] - target[:3, 3]) < .002
    assert rig.servo.active
    assert len(rig.switches) == 1


def test_hard_external_tracking_deviation_still_stops(rig):
    target = rig.kin.forward(rig.q)
    rig.servo.enable(rig.q, target)
    moved = rig.q.copy()
    moved[0] += .6
    before = len(rig.sent)
    with pytest.raises(RuntimeError, match='hard tracking'):
        tick(rig, target, moved)
    assert len(rig.sent) == before


def test_command_lead_holds_instead_of_pausing_immediately(rig):
    target = rig.kin.forward(rig.q)
    rig.servo.enable(rig.q, target)
    target[2, 3] += .12
    saw_hold = False
    for _ in range(90):
        tick(rig, target)
        if rig.servo.waiting_for_feedback:
            saw_hold = True
            np.testing.assert_allclose(rig.sent[-1], rig.sent[-2])
            break
    assert saw_hold
    assert rig.servo.active
