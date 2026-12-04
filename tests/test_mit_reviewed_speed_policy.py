import pytest
from mit_reviewed_speed_policy import ReviewedSpeedMonitor


def test_single_spike_is_logged_but_larger_or_sustained_speed_halts():
    m=ReviewedSpeedMonitor()
    assert m.observe(1,0,0,.3,1,'motion',0)['decision']=='record_review'
    assert m.observe(1,.01,0,.1,1,'motion',1)['decision']!='halt'
    assert m.observe(1,.02,0,.351,1,'motion',2)['decision']=='halt'
    m=ReviewedSpeedMonitor()
    for i in range(3):assert m.observe(1,i*.01,0,.3,1,'motion',i)['decision']!='halt'
    assert m.observe(1,.03,0,.3,1,'motion',3)['decision']=='halt'


def test_position_envelope_state_gap_and_phase_are_preserved():
    m=ReviewedSpeedMonitor()
    assert m.observe(1,0,0,0,0,'motion',0)['decision']=='halt'
    m=ReviewedSpeedMonitor()
    for i in range(11):e=m.observe(1,i*.01,.2*i*.01,.2,1,'motion',i)
    assert e['decision']=='halt'
    m=ReviewedSpeedMonitor()
    m.observe(1,0,0,.3,1,'a',0)
    assert m.observe(1,.02,0,.3,1,'b',1)['decision']=='record_review'
    assert m.observe(1,.03,0,.3,1,'b',2)['decision']=='record_review'
    with pytest.raises(ValueError):m.observe(1,.04,0,float('nan'),1,'b',3)
