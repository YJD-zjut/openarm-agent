import sys
from pathlib import Path
import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
from evaluate_mit_fixed_trial import encoding_profile, evaluate
from analyze_whole_arm_sync import snapshots


def test_profile_refuses_unknown_or_incompatible_decode():
    p = dict(mode='parameter_queries_only', motors={str(j):{
        'CTRL_MODE':{'value':1}, 'PMAX':{'value':12.5},
        'VMAX':{'value':10.}, 'TMAX':{'value':28.}} for j in range(1,8)})
    assert encoding_profile(p)[3]==(10.,28.)
    p['motors']['3']['PMAX']['value']=10
    with pytest.raises(ValueError):
        encoding_profile(p)
    p['motors']['3']['PMAX']['value']=12.5
    p['motors']['5']['VMAX']['value']=None
    with pytest.raises(ValueError):
        encoding_profile(p)


def frames():
    rows=[]
    for tick in range(20):
        for j in range(1,8):
            t=tick*.02+j*.0001
            rows.extend([dict(t=t,phase='initial_hold',id=j,data='8000800000800800'),
                         dict(t=t,phase='initial_hold',id=j+16,data=f'{0x10+j:02x}80008008000000')])
    return rows


def test_common_snapshots_preserve_velocity_gains_and_state():
    samples,_=snapshots(frames(),{j:(10,28) for j in range(1,8)},period=.02)
    assert samples
    for key in ['command_velocity_rad_s','actual_velocity_rad_s','kp','kd',
                'feedforward_sdk','reported_effort_sdk','motor_states']:
        assert len(samples[0][key])==7
    assert samples[0]['motor_states']==[1]*7


def test_incomplete_trial_never_claims_stop_or_pass():
    class Kin:
        def forward(self,q):
            t=np.eye(4); t[:3,3]=q[:3]; return t
    result=evaluate(frames(),{j:(10,28) for j in range(1,8)},Kin())
    assert not result['auto_pass']
    assert not result['execution_allowed']
    assert not result['phases']['initial_hold']['holding']['sufficient_observation']
    assert result['direction_comparison']=={}
