import json
from pathlib import Path

import numpy as np
import pytest

from alignment.jtc_probe_plan import absolute_ik_plan, exit_plan, ResidualDriftMonitor, resolve_exit
from controllers.serial_chain_kinematics import SerialChainKinematics

ROOT = Path(__file__).resolve().parents[1]


def test_recorded_absolute_endpoint_removes_geometric_bias_without_entry_jump():
    e = json.loads((ROOT / "logs/20261020_codec_discrete_xy_02/discrete_tracking.json").read_text())[0]
    kin = SerialChainKinematics.from_urdf_file(ROOT / "generated/v10_bimanual_stock_gravity.urdf","right")
    # The recorded support offset makes the absolute change exceed .012 rad.
    # Do not relax the bound or scale away the intended TCP endpoint to pass.
    with pytest.raises(ValueError,match="Absolute joint step"):
        absolute_ik_plan(e["before"]["q"],e["command_start_rad"],
                         e["predicted_actual_joints_rad"],kin.forward)
    plan = absolute_ik_plan(e["before"]["q"],e["before"]["q"],
                            e["predicted_actual_joints_rad"],kin.forward)
    assert plan["points"][0]["positions"] == e["before"]["q"]
    assert plan["points"][0]["seconds"] == 0.
    assert plan["points"][-1]["positions"] == e["predicted_actual_joints_rad"]
    probe = json.loads((ROOT / "logs/20261020_codec_discrete_xy_02/probe.json").read_text())
    expected = np.array(probe["origin_matrix"])[:3,3]+[.002,0,0]
    assert np.linalg.norm(np.array(plan["endpoint_xyz_m"])-expected) < 1e-8
    assert not plan["execution_authorized"]


@pytest.mark.parametrize("reason",["normal_exit","timeout","feedback_loss","exception","sigint"])
def test_active_exit_has_executable_cancel_not_just_state_flag(reason):
    plan = exit_plan(reason=reason,goal_status="active",feedback_fresh=False,support_confirmed=False)
    assert "cancel_owned_active_goal_and_wait_terminal_status" not in plan["actions"]
    assert "operator_support_required_no_blind_hold" in plan["actions"]
    assert not plan["safe"]
    assert plan["preserve_gravity"] and plan["preserve_integral"]


def test_completed_goal_requires_replacement_not_ineffective_cancel():
    plan = exit_plan(reason="tracking_failure",goal_status="succeeded",feedback_fresh=True,support_confirmed=True)
    assert plan["actions"][0].startswith("replace_completed")
    assert not any("cancel" in s for s in plan["actions"])
    assert not plan["safe"]


def test_missing_support_blocks_measured_reference_replacement():
    plan = exit_plan(reason="timeout",goal_status="succeeded",feedback_fresh=True,support_confirmed=False)
    assert not any("replace" in s for s in plan["actions"])


def test_unknown_goal_no_blind_replacement():
    plan = exit_plan(reason="client_death",goal_status="unknown",feedback_fresh=True,support_confirmed=True)
    assert plan["actions"][0].startswith("query_owned")
    assert not plan["execution_authorized"]


def test_residual_slow_drift_cannot_hide_behind_moving_window():
    monitor = ResidualDriftMonitor()
    with pytest.raises(RuntimeError,match="residual drift"):
        for i in range(201):
            monitor.update(i*.05,np.zeros(7),[i*.000003,0,0])


def test_stable_dwell_and_feedback_failure():
    monitor = ResidualDriftMonitor()
    for i in range(200):
        assert not monitor.update(i*.05,np.zeros(7),np.zeros(3))
    assert monitor.update(10.,np.zeros(7),np.zeros(3))
    with pytest.raises(RuntimeError,match="discontinuity"):
        monitor.update(11.,np.zeros(7),np.zeros(3))


class FakeTransport:
    def __init__(self,status="active",terminal="canceled",fault=None,stable=True):
        self.initial,self.terminal,self.fault,self.stable = status,terminal,fault,stable
        self.calls = []
    def status(self,**kwargs):
        self.calls.append("status")
        return self.initial
    def cancel(self,**kwargs):
        self.calls.append("cancel")
        if self.fault == "cancel": raise TimeoutError("cancel timeout")
    def wait_terminal(self,**kwargs):
        self.calls.append("terminal")
        return self.initial if self.initial != "active" else self.terminal
    def fresh_actual(self,**kwargs):
        self.calls.append("feedback")
        if self.fault == "feedback": raise TimeoutError("feedback stale")
        return np.zeros(7)
    def replace_hold(self,q,**kwargs):
        self.calls.append("replace")
        if self.fault == "replace": raise RuntimeError("hold rejected")
    def verify_hold(self,q,**kwargs):
        self.calls.append("verify")
        return self.stable
    def operator_fault(self,reason):
        self.calls.append("operator")


def test_cancel_execution_and_no_unnecessary_second_hold():
    fake = FakeTransport()
    result = resolve_exit(fake,reason="timeout",support_confirmed=True)
    assert fake.calls == ["status","cancel","terminal","feedback","verify"]
    assert result["outcome"].startswith("hold_observed")


def test_completion_race_replaces_endpoint_after_cancel():
    fake = FakeTransport(terminal="succeeded")
    resolve_exit(fake,reason="timeout",support_confirmed=True)
    assert fake.calls == ["status","cancel","terminal","feedback","replace","verify"]


@pytest.mark.parametrize("status,fault",[("active","cancel"),("succeeded","feedback"),("succeeded","replace")])
def test_failures_escalate_without_retry(status,fault):
    fake = FakeTransport(status=status,fault=fault)
    result = resolve_exit(fake,reason="fault",support_confirmed=True)
    assert result["outcome"] == "operator_support_required"
    assert fake.calls[-1] == "operator"
    assert fake.calls.count("replace") <= 1 and fake.calls.count("cancel") <= 1


def test_hold_drift_escalates_not_success():
    fake = FakeTransport(stable=False)
    result = resolve_exit(fake,reason="normal_exit",support_confirmed=True)
    assert result["outcome"] == "operator_support_required"


def test_recorded_canceled_goal_still_fails_residual_drift_acceptance():
    path = ROOT/"logs/20261020_supported_cancel_physical_03.jsonl"
    rows = [json.loads(line) for line in path.read_text().splitlines()]
    cancel = next(r for r in rows if r["event"] == "cancel_reply")
    terminal = next(r for r in rows if r["event"] == "terminal")
    assert cancel["owned_goal_canceling"] and cancel["return_code"] == 0
    assert terminal["status"] == 5  # CANCELED is not physical stop certification.
    hold = [r for r in rows if r["event"] == "hold_feedback"]
    anchor = next(r for r in rows if r["event"] == "pre_cancel_anchor")
    assert all(np.max(abs(np.array(r["reference"])-anchor["actual_rad"])) == 0 for r in hold)
    monitor = ResidualDriftMonitor()
    with pytest.raises(RuntimeError,match="residual drift"):
        for row in hold:
            monitor.update(row["actual_source_stamp_sec"],row["q"],row["tcp_xyz_m"])
    assert np.linalg.norm(np.array(hold[-1]["tcp_xyz_m"])-hold[0]["tcp_xyz_m"]) == pytest.approx(.000366009299795441)
