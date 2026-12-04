from scripts.observe_left_inactive_can import decode_state


def test_decode_left_state_and_reject_unrelated_frames():
    frame = bytes.fromhex('0180f57ff7ff1a17')
    motor, state, position = decode_state(0x11, frame)
    assert (motor, state) == (1, 0)
    assert abs(position - (0x80f5 * 25 / 65535 - 12.5)) < 1e-12
    assert decode_state(0x12, frame) is None
    assert decode_state(0x11, frame[:4]) is None
    assert decode_state(0x01, frame) is None
