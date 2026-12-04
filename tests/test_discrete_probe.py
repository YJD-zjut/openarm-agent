import numpy as np
import pytest
from scipy.spatial.transform import Rotation

from alignment.discrete_probe import DiscreteStepBudget, PoseSettlingMonitor, pose_errors


def sample(t, x=0., angle=0., q=0.):
    pose=np.eye(4)
    pose[0,3]=x
    pose[:3,:3]=Rotation.from_euler("z",angle,degrees=True).as_matrix()
    return {"ros_timestamp":t,"q":[q]*7,"tcp_matrix":pose.tolist()}


def test_command_preserves_existing_support_offset():
    budget=DiscreteStepBudget(np.full(7,.003))
    goal=budget.propose(np.zeros(7),np.full(7,.001))
    assert np.allclose(goal,.004)
    assert budget.rounds==0
    budget.commit(goal)
    assert budget.rounds==1


def test_step_scaled_not_arbitrarily_clipped_per_axis():
    budget=DiscreteStepBudget(np.zeros(7))
    candidate=budget.propose(np.zeros(7),[.024,.012,0,0,0,0,0])
    assert np.allclose(candidate[:2],[.012,.006])


def test_cumulative_travel_counts_reversals():
    budget=DiscreteStepBudget(np.zeros(7))
    budget.commit(budget.propose(np.zeros(7),np.full(7,.012)))
    budget.commit(budget.propose(np.full(7,.012),np.zeros(7)))
    with pytest.raises(RuntimeError,match="budget"):
        budget.propose(np.zeros(7),np.full(7,.002))


def test_command_cannot_run_away_from_actual():
    budget=DiscreteStepBudget(np.full(7,.009))
    with pytest.raises(RuntimeError,match="budget"):
        budget.propose(np.zeros(7),np.full(7,.012))


def test_finite_correction_count():
    budget=DiscreteStepBudget(np.zeros(7))
    for _ in range(3):budget.commit(budget.propose(np.zeros(7),np.zeros(7)))
    with pytest.raises(RuntimeError,match="count"):
        budget.propose(np.zeros(7),np.zeros(7))


def test_no_response_or_nonimproving_response_cannot_retry():
    with pytest.raises(RuntimeError,match="no resolved"):
        DiscreteStepBudget.require_progress(np.zeros(7),np.zeros(7),2.,1.8)
    with pytest.raises(RuntimeError,match="improve"):
        DiscreteStepBudget.require_progress(np.zeros(7),np.full(7,.001),2.,2.1)
    DiscreteStepBudget.require_progress(np.zeros(7),np.full(7,.001),2.,1.7)


def test_nonfinite_inputs_rejected():
    with pytest.raises(ValueError):DiscreteStepBudget([np.nan]*7)
    with pytest.raises(ValueError):
        DiscreteStepBudget.require_progress(np.zeros(7),[np.nan]*7,2.,1.)
    with pytest.raises(ValueError):pose_errors(np.full((4,4),np.nan),np.eye(4))


def test_quiet_but_off_target_is_not_arrival():
    monitor=PoseSettlingMonitor(np.eye(4))
    for t in np.arange(0,2,.05):
        assert not monitor.update(sample(t,x=.003))


def test_arrival_requires_one_second_and_new_feedback():
    monitor=PoseSettlingMonitor(np.eye(4))
    for t in np.arange(0,1,.05):assert not monitor.update(sample(t))
    assert not monitor.update(sample(monitor.last_stamp))
    assert monitor.update(sample(1.))


@pytest.mark.parametrize("stamp",[.1,.8])
def test_backwards_or_missing_feedback_stops(stamp):
    monitor=PoseSettlingMonitor(np.eye(4))
    monitor.update(sample(.2))
    with pytest.raises(RuntimeError,match="discontinuity"):
        monitor.update(sample(stamp))


def test_motion_inside_error_tolerance_is_not_settled():
    monitor=PoseSettlingMonitor(np.eye(4))
    results=[monitor.update(sample(i*.05,x=.0003*(-1)**i)) for i in range(30)]
    assert not any(results)


def test_orientation_wobble_is_not_settled():
    monitor=PoseSettlingMonitor(np.eye(4))
    results=[monitor.update(sample(i*.05,angle=.1*(-1)**i)) for i in range(30)]
    assert not any(results)
