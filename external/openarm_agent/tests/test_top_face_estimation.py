import pytest
from openarm_agent.top_face_estimation import validate_estimate


def test_offscreen_estimate_preserves_coordinates_and_evidence():
    result = dict(target_visible=True,
                  corners_1000=[[200, -100], [500, -80], [550, 400], [180, 350]],
                  corner_evidence=['offscreen_inferred', 'offscreen_inferred', 'observed', 'observed'],
                  uncertainty_px=12)
    assert validate_estimate(result)['corners_1000'][0][1] == -100
    result['corner_evidence'][0] = 'observed'
    with pytest.raises(ValueError):
        validate_estimate(result)


def test_missing_and_degenerate_geometry():
    assert validate_estimate(dict(target_visible=False, corners_1000=None, corner_evidence=[]))
    with pytest.raises(ValueError):
        validate_estimate(dict(target_visible=True, corners_1000=[[1,1]]*4,
                               corner_evidence=['observed']*4, uncertainty_px=1))
