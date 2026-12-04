import numpy as np
import pytest

from scripts.run_stage3_observation_restore_once import sample_spatial_path


def test_endpoints_and_midpoint():
    q = np.array([np.zeros(7), np.ones(7)*.01, np.ones(7)*.02])
    assert np.array_equal(sample_spatial_path(q, 0), q[0])
    assert np.array_equal(sample_spatial_path(q, 1), q[-1])
    assert np.array_equal(sample_spatial_path(q, .5), q[1])
    assert np.allclose(sample_spatial_path(q, .25), .005)


@pytest.mark.parametrize('fraction', [-.1, 1.1, float('nan')])
def test_invalid_progress(fraction):
    with pytest.raises(AssertionError):
        sample_spatial_path(np.zeros((2,7)), fraction)


@pytest.mark.parametrize('points', [np.zeros((1,7)), np.zeros((2,6)), np.full((2,7),np.nan)])
def test_invalid_path(points):
    with pytest.raises(AssertionError):
        sample_spatial_path(points, .5)


def test_interpolation_stays_in_segment_hull():
    q = np.array([np.zeros(7), np.arange(7)*.001, np.arange(7)*-.001])
    for f in np.linspace(0,1,101):
        value = sample_spatial_path(q, f)
        assert np.all(value >= q.min(axis=0))
        assert np.all(value <= q.max(axis=0))
