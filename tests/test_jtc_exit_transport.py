from types import SimpleNamespace as S

import pytest
from action_msgs.msg import GoalStatus as G

from alignment.jtc_exit_transport import JtcExitTransport
from alignment.jtc_probe_plan import resolve_exit


class Future:
    def __init__(self,value,done=True): self.value,self.ready=value,done
    def done(self): return self.ready
    def result(self): return self.value


class Handle:
    def __init__(self,status=G.STATUS_CANCELED):
        self.status,self.accepted = status,True
        self.goal_id = S(uuid=[1]*16)
        self.cancel_calls = 0
    def cancel_goal_async(self):
        self.cancel_calls += 1
        self.status = G.STATUS_CANCELED
        return Future(S(return_code=0,goals_canceling=[S(goal_id=self.goal_id)]))
    def get_result_async(self):
        return Future(S(status=self.status,result=S(error_code=0,error_string="fake")))


def adapter(authorized=True,status=G.STATUS_CANCELED):
    clock = [0.]
    goals,events,alerts = [],[],[]
    handle = Handle(status)
    def send(goal):
        goals.append(goal)
        return Future(Handle(G.STATUS_SUCCEEDED))
    def spin(seconds): clock[0] += max(.02,seconds)
    state = dict(q=[0.]*7,reference=[0.]*7,tcp_xyz_m=[0.]*3,
                 actual_age_sec=0.,reference_age_sec=0.,
                 actual_source_age_sec=0.,reference_source_age_sec=0.)
    transport = JtcExitTransport(handle=handle,client=S(send_goal_async=send),
        names=[f"j{i}" for i in range(7)],snapshot=lambda:{
            "actual_source_stamp_sec":clock[0],"reference_source_stamp_sec":clock[0],
            **state,"ros_timestamp":clock[0]},
        spin=spin,log=events.append,alert=alerts.append,
        authorized=authorized,clock=lambda:clock[0])
    return transport,handle,state,goals,events,alerts


def test_default_lock_prevents_cancel_and_hold():
    t,h,_,goals,_,_ = adapter(authorized=False)
    with pytest.raises(RuntimeError,match="not authorized"): t.cancel(1.)
    with pytest.raises(RuntimeError,match="not authorized"): t.replace_hold([0.]*7,2.)
    assert h.cancel_calls == 0 and not goals


def test_active_cancel_then_measured_hold_verification():
    t,h,_,goals,events,alerts = adapter(status=G.STATUS_EXECUTING)
    result = resolve_exit(t,reason="timeout",support_confirmed=True)
    assert result["outcome"] == "hold_observed_not_hardware_certified"
    assert h.cancel_calls == 1 and not goals and not alerts
    assert any(e["event"] == "terminal" for e in events)


def test_success_replacement_uses_exact_actual_and_checks_feedback():
    t,h,_,goals,_,alerts = adapter(status=G.STATUS_SUCCEEDED)
    result = resolve_exit(t,reason="normal_exit",support_confirmed=True)
    assert result["outcome"].startswith("hold_observed")
    assert h.cancel_calls == 0 and len(goals) == 1 and not alerts
    assert list(goals[0].trajectory.points[-1].positions) == [0.]*7
    assert list(goals[0].trajectory.points[-1].velocities) == [0.]*7


def test_stale_source_feedback_never_sends_hold():
    t,_,state,goals,_,alerts = adapter(status=G.STATUS_SUCCEEDED)
    state["actual_source_age_sec"] = 1.
    result = resolve_exit(t,reason="fault",support_confirmed=True)
    assert result["outcome"] == "operator_support_required"
    assert not goals and alerts


def test_reference_retained_wrong_endpoint_escalates():
    t,_,state,_,_,alerts = adapter()
    state["reference"] = [.01]*7
    result = resolve_exit(t,reason="fault",support_confirmed=True)
    assert result["outcome"] == "operator_support_required" and alerts


def test_unresponsive_cancel_bounded_timeout_no_retry():
    t,h,_,goals,_,alerts = adapter(status=G.STATUS_EXECUTING)
    h.cancel_goal_async = lambda:Future(None,done=False)
    result = resolve_exit(t,reason="fault",support_confirmed=True)
    assert result["outcome"] == "operator_support_required"
    assert not goals and alerts


def test_empty_cancel_reply_completion_race_checks_terminal_and_replaces():
    t,h,_,goals,_,alerts = adapter(status=G.STATUS_EXECUTING)
    def completed():
        h.status = G.STATUS_SUCCEEDED
        return Future(S(return_code=0,goals_canceling=[]))
    h.cancel_goal_async = completed
    result = resolve_exit(t,reason="timeout",support_confirmed=True)
    assert result["outcome"].startswith("hold_observed")
    assert len(goals) == 1 and not alerts


def test_hold_accepted_but_terminal_failure_never_passes():
    t,_,_,_,_,alerts = adapter(status=G.STATUS_SUCCEEDED)
    new = Handle(G.STATUS_EXECUTING)
    new.get_result_async = lambda:Future(S(status=G.STATUS_ABORTED,
                                           result=S(error_code=-5,error_string="fake failure")))
    t.client.send_goal_async = lambda goal:Future(new)
    result = resolve_exit(t,reason="exit",support_confirmed=True)
    assert result["outcome"] == "operator_support_required" and alerts


def test_transport_connection_error_escalates_without_hold():
    t,h,_,goals,_,alerts = adapter(status=G.STATUS_EXECUTING)
    def broken(): raise OSError("connection lost")
    h.cancel_goal_async = broken
    result = resolve_exit(t,reason="fault",support_confirmed=True)
    assert result["outcome"] == "operator_support_required" and not goals and alerts


def test_log_failure_still_attempts_operator_alert():
    t,_,_,_,_,alerts = adapter()
    def broken(event): raise OSError("disk full")
    t.log = broken
    with pytest.raises(OSError,match="disk full"):
        t.operator_fault("support required")
    assert alerts == ["support required"]


def test_nonzero_result_never_counts_as_success():
    t,h,_,_,_,_ = adapter(status=G.STATUS_SUCCEEDED)
    h.get_result_async = lambda:Future(S(status=G.STATUS_SUCCEEDED,
                                       result=S(error_code=-5,error_string="inconsistent")))
    with pytest.raises(RuntimeError,match="Inconsistent"):
        t.wait_terminal(1.)


def test_missing_support_never_cancels_active_goal():
    t,h,_,goals,_,alerts = adapter(status=G.STATUS_EXECUTING)
    result = resolve_exit(t,reason="exit",support_confirmed=False)
    assert result["outcome"] == "operator_support_required"
    assert h.cancel_calls == 0 and not goals and alerts


def test_cancel_reply_for_other_uuid_is_not_stop_confirmation():
    t,h,_,goals,_,alerts = adapter(status=G.STATUS_EXECUTING)
    h.cancel_goal_async = lambda:Future(S(return_code=0,
        goals_canceling=[S(goal_id=S(uuid=[2]*16))]))
    result = resolve_exit(t,reason="timeout",support_confirmed=True)
    assert result["outcome"] == "operator_support_required"
    assert not goals and alerts


def test_cached_actual_cannot_advance_hold_dwell_using_current_ros_time():
    t,_,state,_,_,alerts = adapter()
    state["actual_source_stamp_sec"] = 0.
    result = resolve_exit(t,reason="exit",support_confirmed=True)
    assert result["outcome"] == "operator_support_required" and alerts
    assert "stopped advancing" in result["error"]


@pytest.mark.parametrize("field",["actual_source_stamp_sec","reference_source_stamp_sec"])
@pytest.mark.parametrize("value",[float("nan"),float("inf"),-1.])
def test_invalid_source_timestamp_rejects_hold_before_send(field,value):
    t,_,state,goals,_,alerts = adapter(status=G.STATUS_SUCCEEDED)
    state[field] = value
    result = resolve_exit(t,reason="exit",support_confirmed=True)
    assert result["outcome"] == "operator_support_required"
    assert not goals and alerts


@pytest.mark.parametrize("timeout",[0.,-1.,float("nan"),float("inf")])
def test_invalid_operation_timeout_fails_even_with_ready_future(timeout):
    t,_,_,_,_,_ = adapter()
    with pytest.raises(ValueError): t._wait(Future(None),timeout)


def test_backward_actual_source_clock_never_verifies_hold():
    t,_,_,_,_,alerts = adapter()
    original = t.snapshot
    count = [0]
    def snapshot():
        state = original()
        count[0] += 1
        if count[0] > 5: state["actual_source_stamp_sec"] = 0.
        return state
    t.snapshot = snapshot
    result = resolve_exit(t,reason="exit",support_confirmed=True)
    assert result["outcome"] == "operator_support_required" and alerts
    assert "discontinuity" in result["error"]


def test_residual_joint_drift_never_verifies_hold():
    t,_,_,_,_,alerts = adapter()
    original = t.snapshot
    count = [0]
    def snapshot():
        state = original()
        count[0] += 1
        state["q"] = [min(count[0]*.00001,.0011)] + [0.]*6
        return state
    t.snapshot = snapshot
    result = resolve_exit(t,reason="exit",support_confirmed=True)
    assert result["outcome"] == "operator_support_required" and alerts


def test_cached_reference_cannot_pass_even_with_fresh_actual():
    t,_,state,_,_,alerts = adapter()
    state["reference_source_stamp_sec"] = 0.
    result = resolve_exit(t,reason="exit",support_confirmed=True)
    assert result["outcome"] == "operator_support_required" and alerts
    assert "reference_source_stamp_sec" in result["error"]


def test_backward_reference_source_clock_never_verifies_hold():
    t,_,_,_,_,alerts = adapter()
    original = t.snapshot
    count = [0]
    def snapshot():
        state = original()
        count[0] += 1
        if count[0] > 5: state["reference_source_stamp_sec"] = 0.
        return state
    t.snapshot = snapshot
    result = resolve_exit(t,reason="exit",support_confirmed=True)
    assert result["outcome"] == "operator_support_required" and alerts
    assert "backwards" in result["error"]
