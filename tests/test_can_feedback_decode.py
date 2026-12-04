import pytest

from scripts.check_can_motor_feedback import decode_position_rad


@pytest.mark.parametrize(('raw', 'expected'), [(0, -12.5), (65535, 12.5), (32768, 0.0001907378)])
def test_decode_position_matches_sdk_limit_mapping(raw, expected):
    data = bytes([0, raw >> 8, raw & 0xff, 0, 0, 0, 0, 0])
    assert decode_position_rad(data) == pytest.approx(expected, abs=1e-7)
