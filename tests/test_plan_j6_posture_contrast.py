import importlib.util
from pathlib import Path

import numpy as np
import pytest

spec = importlib.util.spec_from_file_location('contrast', Path(__file__).resolve().parents[1]/'scripts/plan_j6_posture_contrast.py')
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


def test_only_j5_changes_and_reference_is_preserved():
    reference = np.arange(7)*.1
    path = module.roll_path(reference)
    np.testing.assert_array_equal(path[0], reference)
    np.testing.assert_allclose(path[-1]-reference, [0, 0, 0, 0, .35, 0, 0])
    np.testing.assert_array_equal(path[:, 5], np.full(121, reference[5]))
    assert np.max(abs(np.diff(path, axis=0))) < .012
    np.testing.assert_array_equal(reference, np.arange(7)*.1)


@pytest.mark.parametrize('delta', [0, .36, -.36, float('nan')])
def test_invalid_excursion_rejected(delta):
    with pytest.raises(ValueError):
        module.roll_path(np.zeros(7), delta)


def test_nonfinite_reference_rejected():
    with pytest.raises(ValueError):
        module.roll_path(np.full(7, np.nan))
