import numpy as np
import pytest

from scripts.analyze_restore_load_offline import dense_segments,load_summary


def test_dense_step_preserves_endpoints_and_bounds_every_joint():
    a,b,c = np.zeros(7),np.array([.031,-.02,0,0,0,0,0]),np.ones(7)*.01
    q = dense_segments([a,b,c])
    assert np.allclose(q[0],a) and np.allclose(q[-1],c)
    assert abs(np.diff(q,axis=0)).max() <= .01+1e-12


def test_original_j2_peak_rejected_without_changing_caps():
    values = np.zeros((3,7)); values[:,1] = [0,11.5,2]
    result = load_summary(values)
    assert not result["gravity_screen_passed"]
    assert result["peak_normalized_gravity"] == pytest.approx(11.5/6)


def test_endpoint_overload_cannot_hide_in_safe_transit():
    values = np.zeros((100,7)); values[-1,2] = 3.625
    assert not load_summary(values)["gravity_screen_passed"]


def test_invalid_inputs_rejected():
    with pytest.raises(ValueError): dense_segments([[0]*7,[np.nan]*7])
    with pytest.raises(ValueError): load_summary([[0]*7],np.zeros(7))
