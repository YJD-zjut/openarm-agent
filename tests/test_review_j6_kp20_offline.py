import importlib.util
from pathlib import Path
import sys

import pytest

scripts = Path(__file__).resolve().parents[1]/'scripts'
sys.path.insert(0, str(scripts))
spec = importlib.util.spec_from_file_location('kp_review', scripts/'review_j6_kp20_offline.py')
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


def test_protocol_quantization_is_not_nominal_gain():
    assert module.encoded_kp(20) == pytest.approx(19.902319902319902)
    assert module.encoded_kp(14.52) == pytest.approx(14.407814407814408)


@pytest.mark.parametrize('bad', [-1, 501, float('nan')])
def test_invalid_gain_rejected(bad):
    with pytest.raises(ValueError):
        module.encoded_kp(bad)


def test_existing_error_changes_effect_even_without_reference_step():
    assert module.fixed_state_p_change(14, 20, .02) == pytest.approx(.12)
    assert module.fixed_state_p_change(14, 20, -.02) == pytest.approx(-.12)
    assert module.fixed_state_p_change(14, 20, 0) == 0


def test_nonfinite_error_rejected():
    with pytest.raises(ValueError):
        module.fixed_state_p_change(14, 20, float('nan'))
