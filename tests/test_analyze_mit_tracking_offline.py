import importlib.util
import json
from pathlib import Path

import pytest

spec = importlib.util.spec_from_file_location('mit_offline', Path(__file__).resolve().parents[1] / 'scripts/analyze_mit_tracking_offline.py')
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


def test_command_bit_fields():
    d = module.decode_command(bytes.fromhex('80007ff21c8f57ff'), 45, 54)
    assert d['v_code'] == d['ff_code'] == 2047
    assert d['kp_code'] == 540
    assert d['kd_code'] == 2293
    assert d['q'] == pytest.approx(12.5 / 65535)
    assert d['v'] < 0 and d['ff'] < 0


@pytest.mark.parametrize('data', [b'', bytes.fromhex('fffffffffffffffc')])
def test_special_or_short_command_rejected(data):
    with pytest.raises(ValueError):
        module.decode_command(data, 45, 54)


def test_feedback_fields():
    d = module.decode_feedback(bytes.fromhex('1280008008001c1d'), 45, 54, 2)
    assert d['state'] == 1
    assert d['q'] == pytest.approx(12.5 / 65535)
    assert d['mos'] == 28 and d['rotor'] == 29
    with pytest.raises(ValueError):
        module.decode_feedback(bytes.fromhex('1280008008001c1d'), 45, 54, 4)


def test_pairing_rejects_stale_and_keeps_special(tmp_path):
    path = tmp_path / 'can.jsonl'
    rows = [{'t': 1, 'id': 2, 'phase': 'baseline', 'data': '80007ff21c8f57ff'},
            {'t': 1.01, 'id': 18, 'phase': 'baseline', 'data': '1280008008001c1d'},
            {'t': 2, 'id': 18, 'phase': 'hold', 'data': '1280008008001c1d'},
            {'t': 3, 'id': 2, 'phase': 'hold', 'data': 'fffffffffffffffc'}]
    path.write_text('\n'.join(json.dumps(r) for r in rows))
    result = module.analyze(path)
    assert result['joints']['2']['paired_frames'] == 1
    assert result['unpaired_feedback'] == 1
    assert len(result['special_commands']) == 1
    assert result['joints']['2']['state_codes'] == [1]


@pytest.mark.parametrize('phase', ['restore_segment_1', 'endpoint_observation'])
def test_execution_phases_keep_separate_effort_terms(tmp_path, phase):
    path = tmp_path / 'capture.jsonl'
    rows = [{'t': 1, 'id': 2, 'phase': phase, 'data': '80007ff21c8f57ff'},
            {'t': 1.01, 'id': 18, 'phase': phase, 'data': '1280008008001c1d'}]
    path.write_text('\n'.join(json.dumps(r) for r in rows))
    result = module.analyze(path)['joints']['2']['phases'][phase]
    assert result['samples'] == 1
    assert result['tail_predicted_pd_sdk'] == pytest.approx(
        result['tail_p_term_sdk'] + result['tail_d_term_sdk'] + result['tail_ff_term_sdk'])
    assert result['tail_command_velocity_sdk'] < 0


def test_reference_increment_is_not_target_relative_to_actual():
    result = module.target_motion_semantics(1.7, 1.0, -1.3, -1.3)
    assert result['reference_increment_rad'] == pytest.approx(-3.)
    assert result['target_relative_to_initial_actual_rad'] == pytest.approx(-2.3)
    assert result['actual_increment_rad'] == pytest.approx(-2.3)
    assert result['final_reference_error_rad'] == 0
    assert result['target_relative_to_initial_actual_rad'] == pytest.approx(
        result['reference_increment_rad'] + result['initial_reference_error_rad'])
