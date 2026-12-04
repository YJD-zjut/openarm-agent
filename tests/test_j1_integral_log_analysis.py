import pytest

from scripts.analyze_j1_integral_offline import analyze,nominal_rate


def test_nominal_eligibility_and_limits():
    assert nominal_rate(.01,0.,0.) == pytest.approx(.12)
    assert nominal_rate(-.01,0.,1.) == pytest.approx(-.12)
    assert nominal_rate(.001,0.,1.) == 0.
    assert nominal_rate(.01,.04,0.) == 0.
    assert nominal_rate(.1,0.,0.) == 0.
    assert nominal_rate(.01,0.,1.5) == 0.


def payload():
    return {"samples":[dict(reference_rad=[0.]*7,dynamic_ros_timestamp=i*.05,
        dynamic_age_sec=0.,dynamic_source_age_sec=0.,
        dynamic={"openarm_right_joint1":{"position":.01,"integral_torque":1.-.12*i*.05}})
        for i in range(41)]}


def test_opposing_torque_retention_under_nominal_integrator():
    result = analyze(payload())
    assert result["sampled_rate_residual_rmse_nm_per_sec"] < 1e-12
    assert result["longest_observed_opposite_sign_run_sec"] == pytest.approx(2.)


def test_missing_and_stale_not_fabricated():
    data = payload()
    data["samples"][0]["dynamic"] = {}
    result = analyze(data)
    assert result["missing_or_stale_rows"] == 1


def test_source_gap_rejected():
    data = payload()
    data["samples"][3]["dynamic_ros_timestamp"] += 1.
    with pytest.raises(ValueError,match="discontinuity"):
        analyze(data)
