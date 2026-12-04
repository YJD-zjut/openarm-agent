from pathlib import Path
import json

import numpy as np
import pytest
import yaml

from alignment.task_motion_metrics import TaskMotionCriteria,assess_response,assess_hold,assess_repeatability

ROOT=Path(__file__).resolve().parents[1]


@pytest.fixture
def criteria():
    cfg=yaml.safe_load((ROOT/"config/magnetic_cube_task_acceptance.yaml").read_text())
    assert cfg["execution_authorized"] is False
    return TaskMotionCriteria(**cfg["response"])


def response(gain=1.,lateral=0.):
    t=np.arange(0,8.01,.05)
    ramp=np.clip((t-.5)/2,0,1)
    return t,np.column_stack((.002*gain*ramp,lateral*ramp,np.zeros_like(t)))


def test_predictable_partial_response_does_not_require_exact_two_mm(criteria):
    t,p=response(.6)
    r=assess_response(t,p,[.002,0,0],criteria)
    assert r["task_response_passed"] and r["response_gain"]==pytest.approx(.6)
    assert r["execution_authorized"] is False and r["safety_verified"] is False


def test_historical_scale_under_response_fails_new_task_gate(criteria):
    t,p=response(.08,.00049)
    r=assess_response(t,p,[.002,0,0],criteria)
    assert not r["task_response_passed"] and "response_gain" in r["reasons"]


def test_large_global_offset_does_not_change_relative_response(criteria):
    t,p=response()
    a=assess_response(t,p,[.002,0,0],criteria)
    b=assess_response(t,p+[.1,-.05,.03],[.002,0,0],criteria)
    assert a["task_response_passed"] and b["task_response_passed"]
    assert b["response_gain"]==pytest.approx(a["response_gain"])


@pytest.mark.parametrize("gain,lateral",[(-1,0),(2,0),(1,.002)])
def test_wrong_direction_overshoot_and_coupling_fail(criteria,gain,lateral):
    t,p=response(gain,lateral)
    assert not assess_response(t,p,[.002,0,0],criteria)["task_response_passed"]


def test_late_response_and_short_trace_fail(criteria):
    t=np.arange(0,10.01,.05)
    p=np.column_stack((.002*np.clip((t-6)/2,0,1),np.zeros((len(t),2))))
    assert "response_time" in assess_response(t,p,[.002,0,0],criteria)["reasons"]
    t,p=response()
    assert "response_recording_incomplete" in assess_response(t[:40],p[:40],[.002,0,0],criteria)["reasons"]


def test_quantization_scale_excursion_is_not_automatically_a_safety_failure_or_pass(criteria):
    t=np.arange(0,10.01,.05)
    p=np.zeros((len(t),3)); p[::2,0]=.000366; p[0]=0
    r=assess_hold(t,p,criteria)
    assert r["task_hold_signal_passed"]
    assert not r["historical_precision_gate_passed"]
    assert not r["safety_verified"] and not r["execution_authorized"]


def test_short_hold_stays_incomplete_even_with_small_excursion(criteria):
    t=np.arange(0,3.81,.05)
    r=assess_hold(t,np.zeros((len(t),3)),criteria)
    assert not r["task_hold_signal_passed"] and "hold_recording_incomplete" in r["reasons"]


def test_slow_accumulating_drift_cannot_hide_in_bounded_last_window(criteria):
    t=np.arange(0,10.01,.05)
    p=np.column_stack((t*.00008,np.zeros((len(t),2))))
    r=assess_hold(t,p,criteria)
    assert r["fixed_origin_peak_m"]<criteria.hold_radius_m
    assert not r["task_hold_signal_passed"] and "persistent_model_drift" in r["reasons"]


@pytest.mark.parametrize("kind",["gap","backwards","duplicate","nan"])
def test_invalid_feedback_never_passes_task_metrics(criteria,kind):
    t,p=response()
    if kind=="gap": t[20:]+=1
    if kind=="backwards":t[20]=t[19]-.1
    if kind=="duplicate":t[20]=t[19]
    if kind=="nan":p[20,0]=np.nan
    with pytest.raises(ValueError):assess_response(t,p,[.002,0,0],criteria)


def test_repeatability_rejects_individually_acceptable_but_inconsistent_gains(criteria):
    trials=[]
    for gain in (.6,1.2):
        t,p=response(gain)
        trials.append(assess_response(t,p,[.002,0,0],criteria))
    assert all(r["task_response_passed"] for r in trials)
    r=assess_repeatability(trials,["run1","run2"],criteria)
    assert not r["repeatability_passed"]
    assert "unpredictable_response_gain" in r["reasons"]


def test_repeatable_partial_response_is_a_performance_result_not_execution_approval(criteria):
    trials=[]
    for gain in (.6,.7):
        t,p=response(gain)
        trials.append(assess_response(t,p,[.002,0,0],criteria))
    r=assess_repeatability(trials,["run1","run2"],criteria)
    assert r["repeatability_passed"] and not r["execution_authorized"]


def test_same_recording_cannot_count_twice_and_opposite_directions_are_separate(criteria):
    t,p=response()
    r=assess_response(t,p,[.002,0,0],criteria)
    with pytest.raises(ValueError):assess_repeatability([r,r],["same","same"],criteria)
    opposite={**r,"command_m":[-.002,0,0]}
    with pytest.raises(ValueError):assess_repeatability([r,opposite],["one","two"],criteria)
    assert not assess_repeatability([r],["one"],criteria)["repeatability_passed"]


def test_good_final_median_cannot_hide_a_large_transient(criteria):
    t,p=response()
    p[80,0]=.0045
    r=assess_response(t,p,[.002,0,0],criteria)
    assert r["response_gain"]==pytest.approx(1.)
    assert not r["task_response_passed"] and "transient_overshoot" in r["reasons"]


def test_saved_historical_replay_preserves_failure_and_observation_gap():
    r=json.loads((ROOT/"logs/20261022_magnetic_task_motion_review_03.json").read_text())
    old=r["historical_trial"]
    assert not old["against_intended_2mm"]["task_response_passed"]
    assert old["against_intended_2mm"]["response_gain"]<.25
    assert old["j4_response_gain"]<.1
    assert not old["repaired_command_response_tested"]
    assert r["recording_gap_s"]>25 and not r["complete_handoff_hold_verified"]
    assert not r["execution_authorized"] and not r["safety_verified"]


def test_finite_profile_does_not_enlarge_steps_or_enable_execution():
    cfg=yaml.safe_load((ROOT/"config/magnetic_cube_task_acceptance.yaml").read_text())
    pilot=cfg["finite_pilot"]
    steps=np.asarray(pilot["sequence_mm"],float)
    assert len(steps)==pilot["max_commands"]==8
    assert np.linalg.norm(steps,axis=1).max()==2
    assert np.all(steps[:,1:]==0)
    assert cfg["operator_bench_observation"]["combined_offsets_verified"] is False
    assert cfg["final_geometry"]["acceptance_limits"] is None
    assert cfg["execution_authorized"] is False
