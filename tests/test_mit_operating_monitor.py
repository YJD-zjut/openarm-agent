import io
import json
from pathlib import Path
import sys
import pytest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from mit_operating_monitor import OperatingMonitor,OperatingPolicy
from replay_mit_operating_policy import replay
from evaluate_mit_fixed_trial import encoding_profile


def ramp(speed):
    monitor=OperatingMonitor()
    result=None
    for i in range(11):
        result=monitor.observe(4,i*.01,speed*i*.01,speed,1,'motion',i)
    return result


def test_fixed_policy_distinguishes_diagnostic_review_and_operating_stop():
    assert ramp(.05)['decision']=='within_operating_policy'
    assert ramp(.122)['decision']=='record_review'
    assert ramp(.15)['decision']=='record_review'
    # Approved 0.20 stop bound retains quantization-band conservatism.
    assert ramp(.178)['decision']=='record_review'
    assert ramp(.198)['decision']=='halt'
    assert ramp(.20)['decision']=='halt'
    m=OperatingMonitor()
    assert m.observe(1,0,0,.26,1,'motion',0)['decision']=='halt'
    assert m.observe(2,0,0,0,0,'motion',0)['decision']=='halt'


def test_missing_data_and_invalid_policy_are_not_motion_permission():
    m=OperatingMonitor()
    assert m.observe(1,0,0,0,1,'motion',0)['decision']=='warmup'
    assert m.observe(1,.13,0,0,1,'motion',1)['decision']=='halt'
    with pytest.raises(ValueError):OperatingPolicy(window_stop_upper_rad_s=.30)
    with pytest.raises(ValueError):OperatingPolicy(reported_speed_stop_rad_s=float('inf'))
    with pytest.raises(ValueError):OperatingMonitor().observe(1,0,0,float('nan'),1,'motion',0)


def test_recorded_history_replay_produces_review_events_without_changing_old_decisions():
    root=Path(__file__).resolve().parents[1]
    ranges=encoding_profile(json.loads((root/'results/mit_round1_20261105/current_motor_ranges.json').read_text()))
    source=root/'logs/mit_a_continuation_20261105_01'
    old=json.loads((source/'execution.json').read_text())
    stream=io.StringIO(); result=replay(source/'raw_can.jsonl',ranges,stream)
    assert result['counts']['4']['record_review']>0
    assert not any(c.get('halt',0) for c in result['counts'].values())
    assert not old['completed'] and not result['execution_allowed']
    assert stream.getvalue() and all('previous' in e and 'current' in e for e in result['events'])
