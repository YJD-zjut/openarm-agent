import numpy as np
import pytest

from scripts.diagnose_cube50_table import fit_table_points


def test_table_fit_rejects_cube_points_and_recovers_plane():
    rng = np.random.default_rng(4)
    xy = rng.uniform([.2, -.2], [.6, .2], size=(1500, 2))
    table = np.column_stack([xy, .33 + .01 * xy[:, 0] - .02 * xy[:, 1]])
    table[:, 2] += rng.normal(0, .001, len(table))
    cube = table[:200].copy()
    cube[:, 2] += .05
    result = fit_table_points(np.vstack([table, cube]), np.array([0., 0., 1.]))
    assert result["inlier_fraction"] > .8
    assert result["rms_m"] < .002
    assert result["centroid"][2] == pytest.approx(.334, abs=.005)
    assert .2 <= result["observed_table_xyz_p01"][0] < result["observed_table_xyz_p99"][0] <= .6
    assert result["observed_table_xyz_p99"][2] < .35


def test_table_fit_rejects_insufficient_depth():
    with pytest.raises(ValueError, match="too few"):
        fit_table_points(np.zeros((10, 3)), np.array([0., 0., 1.]))
