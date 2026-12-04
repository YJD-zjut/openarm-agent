import json
from pathlib import Path

import numpy as np
import pytest

from alignment.probe_contract import (
    HoldState, JointArrivalGate, StopHoldProtocol, compare_targets, support_rebase)
from controllers.serial_chain_kinematics import SerialChainKinematics

ROOT = Path(__file__).resolve().parents[1]


def test_recorded_target_bias():
    e = json.loads((ROOT / "logs/20261020_codec_discrete_xy_02/discrete_tracking.json").read_text())[0]
    kin = SerialChainKinematics.from_urdf_file(ROOT / "generated/v10_bimanual_stock_gravity.urdf", "right")
    result = compare_targets(e["before"]["q"], e["command_start_rad"],
                             e["predicted_actual_joints_rad"], kin.forward)
    assert np.allclose(result["legacy_support_offset_rad"], e["joint_command_rad"])
    assert np.allclose(result["absolute_ik_rad"], e["predicted_actual_joints_rad"])
    assert np.linalg.norm(result["legacy_minus_ik_xyz_m"]) == pytest.approx(.0011829, abs=1e-6)


def test_support_accounting_preserves_pd_plus_integral():
    rng = np.random.default_rng(42)
    for _ in range(100):
        q = rng.normal(size=7)
        ref = q+rng.uniform(-.004, .004, 7)
        kp = np.array([72,72,62,60,14,14,14])
        integral = rng.uniform(-.1, .1, 7)
        result = support_rebase(q, ref, kp, integral, np.ones(7))
        assert np.allclose(kp*(ref-q)+integral,
                           np.array(result["dedicated_support_nm"])+result["retained_integral_nm"])
        assert not result["deployable"]


def test_support_transfer_rejects_instead_of_clipping():
    with pytest.raises(RuntimeError, match="allowance"):
        support_rebase(np.zeros(7),np.ones(7),np.ones(7),np.ones(7),np.full(7,.1))


@pytest.mark.parametrize("missing", ["trajectory_retired", "atomic_support", "integral_frozen", "watchdog_available"])
def test_cancel_or_partial_handoff_never_proves_stop(missing):
    p = StopHoldProtocol()
    p.request("tracking failure")
    flags = dict(trajectory_retired=True, atomic_support=True,
                 integral_frozen=True, watchdog_available=True)
    flags[missing] = False
    p.acknowledge(**flags)
    assert p.state == HoldState.FAULT


def test_hold_requires_ack_and_stable_feedback():
    p = StopHoldProtocol()
    p.request("shutdown")
    p.acknowledge(trajectory_retired=True,atomic_support=True,
                  integral_frozen=True,watchdog_available=True)
    p.observe(feedback_fresh=True,stable=False)
    assert p.state == HoldState.HOLD_MONITORING
    p.observe(feedback_fresh=True,stable=True)
    assert p.state == HoldState.HOLD_VERIFIED


@pytest.mark.parametrize("fresh,timeout", [(False,False),(True,True)])
def test_feedback_loss_or_timeout_faults(fresh,timeout):
    p = StopHoldProtocol()
    p.request("failure")
    p.acknowledge(trajectory_retired=True,atomic_support=True,
                  integral_frozen=True,watchdog_available=True)
    p.observe(feedback_fresh=fresh,stable=False,deadline_expired=timeout)
    assert p.state == HoldState.FAULT


def test_recorded_actual_fails_joint_arrival():
    e = json.loads((ROOT / "logs/20261020_codec_discrete_xy_02/discrete_tracking.json").read_text())[0]
    gate = JointArrivalGate(e["predicted_actual_joints_rad"])
    for t in np.arange(0,3,.05):
        assert not gate.update(t,e["after"]["q"])


def test_arrival_needs_continuous_accuracy():
    gate = JointArrivalGate(np.zeros(7))
    for t in np.arange(0,2,.05):
        assert not gate.update(t,np.zeros(7))
    assert not gate.update(gate.last_stamp,np.zeros(7))
    assert gate.update(2.,np.zeros(7))
    with pytest.raises(RuntimeError,match="discontinuity"):
        gate.update(3.,np.zeros(7))


def test_in_tolerance_oscillation_not_arrival():
    gate = JointArrivalGate(np.zeros(7))
    for i in range(60):
        assert not gate.update(i*.05,np.full(7,.0007*(-1)**i))


def test_nonfinite_rejected():
    with pytest.raises(ValueError):
        JointArrivalGate([np.nan]*7)
    with pytest.raises(ValueError):
        JointArrivalGate(np.zeros(7)).update(np.nan,np.zeros(7))


@pytest.mark.parametrize("method", ["move","discrete_move","feedback_move","persistent_move","start_persistent"])
def test_all_probe_motion_entrypoints_refuse_without_ros_access(method):
    from scripts.probe_wrist_local_jacobian import Probe
    node = object.__new__(Probe)
    args = () if method == "start_persistent" else (np.array([.002,0,0]),np.eye(3))
    with pytest.raises(RuntimeError,match="Physical probes suspended"):
        getattr(node,method)(*args)


def test_compensation_source_timestamp_and_missing_interfaces():
    from types import SimpleNamespace as S
    from scripts.probe_wrist_local_jacobian import Probe
    node = object.__new__(Probe)
    node.names = ["right_joint4"]
    msg = S(header=S(stamp=S(sec=12,nanosec=500000000)),
            joint_names=["right_joint4","left_joint4"],
            interface_values=[S(interface_names=["integral_torque"],values=[1.5]),
                              S(interface_names=["effort"],values=[2.])])
    node.on_compensation(msg)
    assert node.compensation_snapshot["ros_timestamp"] == 12.5
    assert node.compensation_snapshot["interfaces"] == {"right_joint4":{"integral_torque":1.5}}
    assert "effort" not in node.compensation_snapshot["interfaces"]["right_joint4"]


def test_execute_cli_refuses_before_creating_session(tmp_path):
    import subprocess
    import sys
    session = tmp_path / "must_not_exist"
    result = subprocess.run([sys.executable,str(ROOT / "scripts/probe_wrist_local_jacobian.py"),
                             "--session",str(session),"--execute"],
                            capture_output=True,text=True,timeout=10)
    assert result.returncode == 2
    assert "Physical probes suspended" in result.stderr
    assert not session.exists()
