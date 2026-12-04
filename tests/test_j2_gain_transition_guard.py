import sys
from pathlib import Path
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from run_j2_kp_transition_once import validate_snapshot


def snapshot():
    kp=[540,540,495,475,108,163,108,245]
    kd=[2293,2129,1638,1474,655,573,491,1638]
    state={}
    for j in range(1,9):
        state['actual',j]=(1.,dict(q=0.,v=0.,state=1))
        state['command',j]=(1.,dict(q=0.,v_code=2047,kp_code=kp[j-1],kd_code=kd[j-1]))
    return state


def test_only_j2_gain_can_change_without_position_publisher():
    s=snapshot();codes,_=validate_snapshot(s,1.01,None)
    s['command',2][1]['kp_code']=600
    assert validate_snapshot(s,1.01,codes)[1]==600
    s['command',4][1]['kp_code']+=1
    with pytest.raises(RuntimeError):validate_snapshot(s,1.01,codes)


@pytest.mark.parametrize('issue',['stale','state','position','velocity','error','kd','target_v'])
def test_unsafe_gain_changes_are_rejected(issue):
    s=snapshot();codes,_=validate_snapshot(s,1.01,None)
    if issue=='stale':s['actual',7]=(.9,s['actual',7][1])
    if issue=='state':s['actual',2][1]['state']=0
    if issue=='position':s['command',1][1]['q']=.001
    if issue=='velocity':s['actual',6][1]['v']=.051
    if issue=='error':s['actual',2][1]['q']=.021
    if issue=='kd':s['command',3][1]['kd_code']+=1
    if issue=='target_v':s['command',5][1]['v_code']=2048
    with pytest.raises(RuntimeError):validate_snapshot(s,1.01,codes)
