import struct

import pytest

from scripts.watch_j6_disabled_feedback import parse_disabled_feedback, state_query_frame


def test_only_j6_state_read_is_sent():
    frame = state_query_frame()
    assert struct.unpack_from('=IBB', frame) == (0x7ff, 8, 1)
    assert frame[8:16] == bytes([6, 0, 0xcc, 0, 0, 0, 0, 0])


def test_disabled_feedback_decode():
    frame = struct.pack('=IBB2x64s', 0x16, 8, 1, bytes([6, 0x80, 0, 0, 0, 0, 0, 0]))
    q, raw = parse_disabled_feedback(frame)
    assert q == pytest.approx(32768 * 25 / 65535 - 12.5)
    assert raw.startswith('068000')


@pytest.mark.parametrize('status', [1, 8, 10, 14])
def test_enabled_or_faulted_motor_refuses_manual_check(status):
    frame = struct.pack('=IBB2x64s', 0x16, 8, 1, bytes([(status << 4) | 6, 0, 0, 0, 0, 0, 0, 0]))
    with pytest.raises(RuntimeError, match='not DISABLED'):
        parse_disabled_feedback(frame)


def test_unrelated_and_short_frames_are_ignored():
    assert parse_disabled_feedback(b'') is None
    assert parse_disabled_feedback(struct.pack('=IBB2x64s', 0x15, 8, 1, bytes(8))) is None
