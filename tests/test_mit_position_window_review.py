import io
import json
from pathlib import Path
import sys
import pytest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from mit_position_window_review import JointWindowReview,interval_review,save_event,replay
from evaluate_mit_fixed_trial import encoding_profile


def test_position_quantization_prevents_false_certainty_at_boundary():
    step=25/65535
    edge=interval_review(32*step,.099697746,step,.12)
    assert edge['classification']=='boundary_uncertain'
    assert edge['interval_lower_rad_s']<.12<edge['interval_upper_rad_s']
    assert interval_review(40*step,.1,step,.12)['classification']=='above_quantization_band'
    assert interval_review(-20*step,.1,step,.12)['classification']=='below_limit'
    timing=interval_review(32*step,.099697746,step,.12,.002)
    assert timing['interval_lower_rad_s']<edge['interval_lower_rad_s']
    assert timing['interval_upper_rad_s']>edge['interval_upper_rad_s']
    assert interval_review(.01,.1,step,.12,.05)['classification']=='unavailable'


def test_each_joint_uses_own_timestamps_and_gaps_are_not_zero_speed():
    m=JointWindowReview()
    for i in range(11):
        t=i*.01
        one=m.observe(1,t,.05*t,'motion',i)
        two=m.observe(2,t+.004,.05*t,'motion',i)
    assert one['abs_velocity_rad_s']==pytest.approx(.05)
    assert two['abs_velocity_rad_s']==pytest.approx(.05)
    assert two['previous']['t']==pytest.approx(.004)
    gap=m.observe(1,.15,.0075,'motion',11)
    assert gap['classification']=='unavailable' and 'gap' in gap['reason']
    with pytest.raises(ValueError,match='strictly increase'): m.observe(1,.15,0.,'motion',12)
    assert m.observe(2,.2,.01,'new_phase',12)['classification']=='unavailable'


def test_event_is_flushed_before_caller_failure():
    class Writer(io.StringIO):
        did_flush=False
        def flush(self): self.did_flush=True; super().flush()
    stream=Writer(); event=dict(joint=4,current={'t':1.,'q':.1},previous={'t':.9,'q':.0878},classification='boundary_uncertain')
    try:
        save_event(stream,event)
        raise RuntimeError('Simulated subsequent decision failure')
    except RuntimeError: pass
    assert stream.did_flush and json.loads(stream.getvalue())==event


def test_real_continuation_replay_keeps_borderline_event_and_all_joint_context():
    root=Path(__file__).resolve().parents[1]
    ranges=encoding_profile(json.loads((root/'results/mit_round1_20261105/current_motor_ranges.json').read_text()))
    stream=io.StringIO()
    result=replay(root/'logs/mit_a_continuation_20261105_01/raw_can.jsonl',ranges,event_stream=stream)
    j4=result['joints']['4']
    assert j4['counts'].get('above_quantization_band',0)==0
    assert j4['counts']['boundary_uncertain']==2
    assert all(set(x['all_joint_feedback'])==set(map(str,range(1,8))) for x in j4['events'])
    assert len(stream.getvalue().splitlines())==2
    assert not result['execution_allowed'] and not result['runtime_integration_performed']
