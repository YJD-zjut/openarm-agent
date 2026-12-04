import pytest

from scripts.check_table_scene_coverage import check_observed_table_coverage


def diagnostic():
    frame = {
        "inlier_fraction": .96,
        "rms_m": .0015,
        "observed_table_xyz_p01": [.16, -.26, .287],
        "observed_table_xyz_p99": [.44, .11, .327],
    }
    return {"frames": [frame] * 8}


def test_observed_table_above_scene_is_rejected():
    result = check_observed_table_coverage(
        diagnostic(), x_min=.12, x_max=.82, y_min=-.425, y_max=.425,
        top_z=.31, margin_m=.02)
    assert result["status"] == "observed_table_outside_scene"
    assert result["violations"] == ["table_top_clearance"]
    assert result["required_top_z_at_least_m"] == pytest.approx(.347)


def test_clear_observed_roi_is_not_whole_table_verification():
    result = check_observed_table_coverage(
        diagnostic(), x_min=.12, x_max=.82, y_min=-.425, y_max=.425,
        top_z=.35, margin_m=.02)
    assert result["status"] == "observed_roi_not_disproved"
    assert result["scope"] == "observed_roi_only"


def test_insufficient_valid_frames_cannot_pass():
    payload = diagnostic()
    payload["frames"][-4:] = [{"inlier_fraction": .7, "rms_m": .008}] * 4
    result = check_observed_table_coverage(
        payload, x_min=.12, x_max=.82, y_min=-.425, y_max=.425,
        top_z=.35, margin_m=.02)
    assert result["status"] == "insufficient_data"
