import pytest
from scripts.first_segment_interruption_math import target, full_segment_target, second_segment_target


def test_only_first_two_seconds():
    start, end = [0.0] * 7, [1.0] * 7
    assert target(start, end, 0.0) == start
    assert target(start, end, 2.0) == pytest.approx([0.035493827160493825] * 7)
    with pytest.raises(ValueError):
        target(start, end, 2.001)
    with pytest.raises(ValueError):
        target(start, end, -0.01)


def test_full_segment_has_fixed_endpoints_and_duration():
    assert full_segment_target([0.0] * 7, [1.0] * 7, 0) == [0.0] * 7
    assert full_segment_target([0.0] * 7, [1.0] * 7, 12) == [1.0] * 7
    assert full_segment_target([0.0] * 7, [1.0] * 7, 6) == [0.5] * 7
    with pytest.raises(ValueError):
        full_segment_target([0.0] * 7, [1.0] * 7, 12.01)


def test_second_segment_has_fixed_endpoints_and_duration():
    assert second_segment_target([0.0] * 7, [1.0] * 7, 0) == [0.0] * 7
    assert second_segment_target([0.0] * 7, [1.0] * 7, 14) == [1.0] * 7
    assert second_segment_target([0.0] * 7, [1.0] * 7, 7) == [0.5] * 7
    with pytest.raises(ValueError):
        second_segment_target([0.0] * 7, [1.0] * 7, 14.01)
