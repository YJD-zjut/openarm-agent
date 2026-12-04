import numpy as np
import pytest

from alignment.probe_response_gate import ProbeResponseGate


def test_initial_support_offset_is_preserved():
    gate=ProbeResponseGate([.002], [0.])
    assert gate.allow([.002], [0.], 0.)


def test_stationary_feedback_cannot_accumulate_commands():
    gate=ProbeResponseGate([0.], [0.])
    assert gate.allow([.001], [0.], 0.)
    assert not gate.allow([.002], [0.], .1)
    with pytest.raises(RuntimeError, match="response timeout"):
        gate.allow([.002], [0.], 1.61)


def test_actual_progress_releases_gate():
    gate=ProbeResponseGate([0.], [0.])
    assert not gate.allow([.002], [0.], 0.)
    assert gate.allow([.002], [.001], 1.)
    assert gate.blocked_since is None


def test_opposite_direction_and_nonfinite_are_guarded():
    gate=ProbeResponseGate([.002], [0.])
    assert not gate.allow([-.002], [0.], 0.)
    with pytest.raises(RuntimeError, match="Nonfinite"):
        gate.allow([np.nan], [0.], .1)
