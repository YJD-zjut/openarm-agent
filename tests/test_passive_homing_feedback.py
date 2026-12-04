import pytest

from calibration.passive_homing_feedback import FeedbackCache


def packet(motor, state=1, temperature=25):
    return bytes([(state << 4) | motor, 128, 0, 128, 8, 0, temperature, temperature])


def test_gripper_identity_does_not_alias_j1():
    cache = FeedbackCache()
    cache.ingest(0x11, packet(1), 10.)
    cache.ingest(0x18, packet(8), 10.)
    assert cache.require(0, 10.1)['stamp'] == 10.
    assert cache.require(7, 10.1)['stamp'] == 10.
    assert len(cache.rows) == 2


@pytest.mark.parametrize('now', [9.9, 10.3])
def test_old_or_future_timestamp_rejected(now):
    cache = FeedbackCache()
    cache.ingest(0x11, packet(1), 10.)
    with pytest.raises(RuntimeError, match='clock discontinuity'):
        cache.require(0, now)


def test_state_temperature_and_missing_feedback_rejected():
    cache = FeedbackCache()
    with pytest.raises(RuntimeError, match='missing'):
        cache.require(0, 10.)
    cache.ingest(0x11, packet(1, state=0), 10.)
    with pytest.raises(RuntimeError, match='state'):
        cache.require(0, 10.1)
    cache.ingest(0x11, packet(1, temperature=65), 10.2)
    with pytest.raises(RuntimeError, match='temperature'):
        cache.require(0, 10.3)


def test_malformed_or_nonincreasing_frame_rejected():
    cache = FeedbackCache()
    with pytest.raises(RuntimeError, match='Malformed'):
        cache.ingest(0x11, packet(2), 10.)
    cache.ingest(0x11, packet(1), 10.)
    with pytest.raises(RuntimeError, match='Non-increasing'):
        cache.ingest(0x11, packet(1), 10.)
