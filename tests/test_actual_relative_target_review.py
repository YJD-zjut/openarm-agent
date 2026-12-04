import importlib.util
from pathlib import Path

import numpy as np
import pytest

spec = importlib.util.spec_from_file_location('target_review', Path(__file__).resolve().parents[1]/'scripts/review_actual_relative_targets_offline.py')
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


def test_same_reference_has_no_instantaneous_p_change():
    np.testing.assert_array_equal(module.p_change(np.ones(7), np.ones(7), np.ones(7)*20), np.zeros(7))


def test_reset_removes_existing_position_support():
    result = module.p_change(np.ones(7)*.1, np.zeros(7), np.ones(7)*20)
    np.testing.assert_allclose(result, np.ones(7)*-2)


@pytest.mark.parametrize('bad', [np.ones(6), np.full(7, np.nan)])
def test_invalid_target_rejected(bad):
    with pytest.raises(ValueError):
        module.p_change(np.zeros(7), bad, np.ones(7))


def test_negative_stiffness_rejected():
    with pytest.raises(ValueError):
        module.p_change(np.zeros(7), np.zeros(7), -np.ones(7))


def test_continuous_ik_starts_at_existing_reference_and_reaches_actual_goal():
    kin = module.SerialChainKinematics.from_urdf_file(module.ROOT/'generated/v10_bimanual_stock_gravity.urdf', 'right')
    q = np.array([.79335,.99164,-1.16979,1.89117,.95808,.71126,-1.38082])
    goal = kin.forward(q)
    goal[0, 3] += .020
    path = module.continuous_path(kin, q, goal)
    np.testing.assert_array_equal(path[0], q)
    np.testing.assert_allclose(kin.forward(path[-1]), goal, atol=1e-5)
    assert np.max(abs(np.diff(path, axis=0))) < .012


def test_zero_actual_displacement_can_still_change_reference_support():
    kin = module.SerialChainKinematics.from_urdf_file(module.ROOT/'generated/v10_bimanual_stock_gravity.urdf', 'right')
    actual = np.array([.79335,.99164,-1.16979,1.89117,.95808,.71126,-1.38082])
    reference = actual.copy()
    reference[1] += .02
    path = module.continuous_path(kin, reference, kin.forward(actual))
    np.testing.assert_array_equal(path[0], reference)
    np.testing.assert_allclose(kin.forward(path[-1]), kin.forward(actual), atol=1e-5)
    np.testing.assert_array_equal(module.p_change(reference, path[0], np.ones(7)*20), np.zeros(7))
    assert np.max(abs(module.p_change(reference, path[-1], np.ones(7)*20))) > .1
