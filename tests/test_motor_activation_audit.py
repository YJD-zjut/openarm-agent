from scripts.audit_motor_activation_capture import audit


def test_only_first_enabled_does_not_pass():
    rows = [{'id': 1, 'data': 'fffffffffffffffc'}]
    rows.extend({'id': j+16, 'data': f'{(0x10 if j == 1 else 0) + j:02x}' + '80008008001c1d'} for j in range(1, 8))
    result = audit(rows)
    assert not result['all_seven_enabled_confirmed']
    assert result['captured_enable_frames'] == {1: 1}


def test_all_seven_enabled():
    rows = [{'id': j+16, 'data': f'{j+16:02x}' + '80008008001c1d'} for j in range(1, 8)]
    assert audit(rows)['all_seven_enabled_confirmed']


def test_enable_frame_without_feedback_is_not_proof():
    assert not audit([{'id': 1, 'data': 'fffffffffffffffc'}])['all_seven_enabled_confirmed']


def test_disable_and_empty_capture():
    result = audit([{'id': 2, 'data': 'fffffffffffffffd'}])
    assert result['captured_disable_frames'] == {2: 1}
    assert not audit([])['all_seven_enabled_confirmed']
