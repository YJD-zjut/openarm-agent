"""Offline arithmetic matching SDK double_to_uint; no SDK or CAN writes."""

import numpy as np
import pytest

from scripts.position_code_math import intended_position_code, stable_position_command


def test_position_decode_reencode_can_lose_one_tick():
    codes = np.arange(65536)
    decoded = codes * 25. / 65535 - 12.5
    encoded = ((decoded + 12.5) / 25. * 65535).astype(int)
    assert np.any(encoded != codes)
    assert np.max(np.abs(encoded - codes)) == 1


def test_interior_representatives_preserve_every_position_code():
    codes = np.arange(65536)
    command = np.minimum((codes + .5) * 25. / 65535 - 12.5, 12.5)
    encoded = ((command + 12.5) / 25. * 65535).astype(int)
    assert np.array_equal(encoded, codes)


def test_sender_preserves_all_decoded_reference_codes():
    for code in range(65536):
        decoded = code * 25. / 65535 - 12.5
        assert intended_position_code(decoded) == code
        command = stable_position_command(decoded)
        assert int((command + 12.5) / 25. * 65535) == code


@pytest.mark.parametrize("value", [float("nan"), float("inf"), -12.6, 12.6])
def test_sender_rejects_invalid_position(value):
    with pytest.raises(ValueError):
        stable_position_command(value)
