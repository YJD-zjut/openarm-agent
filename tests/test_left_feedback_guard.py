import pytest

from src.alignment.left_feedback_guard import LeftFeedbackGuard


def test_guard_reports_missing_stale_enabled_and_motion():
    guard = LeftFeedbackGuard((0.0,) * 7, 0.2, 0.01)
    states = {i: (10.0, 0, 0.0) for i in range(1, 8)}
    assert guard.check(10.1, states) is None
    assert guard.check(10.3, states) == 'stale_feedback_j1'
    assert guard.check(10.1, {i: v for i, v in states.items() if i != 3}) == 'missing_feedback_j3'
    assert guard.check(10.1, {**states, 4: (10.0, 1, 0.0)}) == 'left_motor_not_disabled_j4'
    assert guard.check(10.1, {**states, 5: (10.0, 0, 0.02)}) == 'left_moved_j5'
    assert guard.check(10.1, {**states, 7: (10.0, 0, float('nan'))}) == 'invalid_feedback_j7'


def test_guard_refuses_invalid_limits_and_future_timestamp():
    with pytest.raises(ValueError):
        LeftFeedbackGuard((0.0,) * 7, 0.2, 0)
    guard = LeftFeedbackGuard((0.0,) * 7, 0.2, 0.01)
    assert guard.check(9.9, {i: (10.0, 0, 0.0) for i in range(1, 8)}) == 'stale_feedback_j1'
