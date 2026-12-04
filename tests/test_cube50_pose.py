import numpy as np
import pytest

from perception.cube50_pose import (estimate_tabletop_cube50, estimate_top_square_orientation,
                                    upward_table_plane)


def test_downward_calibration_plane_is_flipped_before_cube_fit():
    normal, offset = upward_table_plane([0., 0., -1.], .26)
    np.testing.assert_allclose(normal, [0., 0., 1.])
    assert offset == pytest.approx(-.26)
    xs, ys = np.meshgrid(np.linspace(.30, .35, 10), np.linspace(-.10, -.05, 10))
    top = np.column_stack([xs.ravel(), ys.ravel(), np.full(xs.size, .31)])
    table = top.copy()
    table[:, 2] = .26
    result = estimate_tabletop_cube50(np.vstack([top, table]), [0., 0., -1.], .26)
    np.testing.assert_allclose(result.center_base_xyz, [.325, -.075, .285], atol=.002)
    assert result.connector_T_base is None
    assert result.quality['nominal_size_m'] == pytest.approx(.05)


def test_empty_or_only_table_points_are_rejected():
    points = np.tile([.3, -.1, .26], (60, 1))
    with pytest.raises(ValueError, match='cube points'):
        estimate_tabletop_cube50(points, [0., 0., -1.], .26)


def test_partial_surface_is_not_reported_as_grasp_ready():
    xs = np.linspace(.30, .36, 12)
    ys = np.linspace(-.08, -.075, 8)
    xx, yy = np.meshgrid(xs, ys)
    narrow_strip = np.column_stack([xx.ravel(), yy.ravel(), np.full(xx.size, .31)])
    with pytest.raises(ValueError, match="surface coverage"):
        estimate_tabletop_cube50(narrow_strip, [0., 0., 1.], -.26)


def test_wrong_height_is_not_reported_as_grasp_ready():
    xs, ys = np.meshgrid(np.linspace(.30, .35, 10), np.linspace(-.10, -.05, 10))
    high_top = np.column_stack([xs.ravel(), ys.ravel(), np.full(xs.size, .33)])
    with pytest.raises(ValueError, match="top height"):
        estimate_tabletop_cube50(high_top, [0., 0., 1.], -.26)


@pytest.mark.parametrize('yaw_deg', [-28., -6., 39., 84.])
def test_top_square_edges_recover_yaw_modulo_ninety(yaw_deg):
    xs, ys = np.meshgrid(np.linspace(-.025, .025, 27), np.linspace(-.025, .025, 27))
    local = np.column_stack([xs.ravel(), ys.ravel()])
    angle = np.deg2rad(yaw_deg)
    rotation_xy = np.array([[np.cos(angle), -np.sin(angle)],
                            [np.sin(angle), np.cos(angle)]])
    xy = local @ rotation_xy.T + [.3, -.18]
    points = np.column_stack([xy, np.full(len(xy), .31)])
    rotation, uncertainty, quality = estimate_top_square_orientation(points, [0., 0., 1.], -.26)
    measured = np.rad2deg(np.arctan2(rotation[1, 0], rotation[0, 0]))
    error = (measured - yaw_deg + 45.) % 90. - 45.
    assert abs(error) < 1.0
    assert uncertainty <= 8.0
    np.testing.assert_allclose(quality['top_footprint_size_m'], [.05, .05], atol=.001)


def test_top_square_edges_reject_sparse_top():
    with pytest.raises(ValueError, match='top-face'):
        estimate_top_square_orientation(np.zeros((60, 3)), [0., 0., 1.], 0.)
