import numpy as np
import pytest
from controllers.arrival_check import assess_arrival, StableArrival, validate_goal_margin_path


class Kinematics:
    def forward(self, q):
        t = np.eye(4)
        t[:3, 3] = q[:3]
        return t


def test_good_arrival():
    assert assess_arrival(Kinematics(), [0]*7, [0]*7, [0]*3)["passed"]


def test_tracking_error_rejected():
    assert not assess_arrival(Kinematics(), [0]*7, [.01,0,0,0,0,0,0], [0]*3)["passed"]


def test_cancelling_errors_still_rejected():
    result = assess_arrival(Kinematics(), [.005,0,0,0,0,0,0], [0]*7, [0]*3)
    assert result["requested_error_m"] == 0
    assert not result["passed"]


def test_nonfinite_rejected():
    with pytest.raises(ValueError):
        assess_arrival(Kinematics(), [0]*7, [0]*7, [float('nan'),0,0])


def test_arrival_requires_continuous_window():
    window = StableArrival(3)
    assert not window.update(True, 0)
    assert not window.update(True, 2)
    assert not window.update(False, 3)
    assert not window.update(True, 4)
    assert not window.update(True, 6)
    assert window.update(True, 7)


def test_stale_feedback_resets_arrival():
    window = StableArrival(3)
    assert not window.update(True, 0)
    assert not window.update(True, 3, feedback_fresh=False)
    assert not window.update(True, 4)
    assert window.update(True, 7)


def test_arrival_rejects_clock_reversal():
    window = StableArrival()
    window.update(True, 1)
    with pytest.raises(ValueError):
        window.update(True, 0)


def test_near_limit_start_can_escape():
    points = [{"positions_rad": [x]} for x in [1.55, 1.5, 1.4]]
    validate_goal_margin_path(["joint"], points, {"joint": [-1.47, 1.47]})


def test_near_limit_path_cannot_move_further_out():
    points = [{"positions_rad": [x]} for x in [1.55, 1.56, 1.4]]
    with pytest.raises(ValueError):
        validate_goal_margin_path(["joint"], points, {"joint": [-1.47, 1.47]})


def test_near_limit_endpoint_rejected():
    points = [{"positions_rad": [x]} for x in [1.4, 1.5]]
    with pytest.raises(ValueError):
        validate_goal_margin_path(["joint"], points, {"joint": [-1.47, 1.47]})
