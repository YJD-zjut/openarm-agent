"""Synthetic identity negatives and the archived Panda positive, without integration."""
import numpy as np
from pathlib import Path
from rua_r04.panda import sample
from rua_r04.stream import Stream
from rua_perception.state import SelfWorld
from rua_perception.observation import Observation,Identity


def controls():
    m=SelfWorld()
    def frame(n,xs,*,depth=1.,hand=0.,t=None):
        key=str(n)
        rgb=np.zeros((32,64,3),np.uint8)
        for x in xs:rgb[8:20,x:x+8]=[250,204,12]
        b=dict(body_id='fixture',frame='base',time_s=n if t is None else t,state_id=key,tcp_m=[hand,0.,0.])
        m.record_body(b)
        a=Observation(Identity(key,key,'chest',b['time_s'],'base','synthetic'),rgb,
                      np.full((32,64),depth),np.diag([100.,100.,1.]),np.eye(4),b)
        m.attach(a)
        return a
    seed=frame(1,[8])
    r=Stream(m,'cue',seed,[9,10],run='controls')
    def add(o,k,closed=True):
        return r.ingest(o,k,dict(left=closed,right=closed),replay=True)
    add(seed,1)
    assert add(frame(2,[8]),2)['delta_m']==[0,0,0]
    e=add(frame(3,[12],hand=.04),3)
    assert e['translating_error_m']<1e-9 and e['stationary_error_m']>.03
    assert add(frame(4,[]),4)['inference']=='appearance_unresolved'
    e=add(frame(5,[45]),5)
    assert e['identity']=='reappeared_unconfirmed' and e['delta_m'] is None
    assert add(frame(6,[12,45]),6)['status']=='ambiguous'
    assert add(frame(7,[12],depth=0.),7)['status']=='depth_unknown'
    add(frame(8,[12]),8)
    assert add(frame(9,[12]),9,False)['inference']=='contact_evidence_lost'
    r.receipt('move','unknown',9)
    assert all(x['historical'] and x['load'] is None for x in r.read(9)['events'])
    for o,k in [(frame(10,[12],t=7),10),(frame(11,[12]),8),(seed,12)]:
        try:add(o,k)
        except ValueError:continue
        raise AssertionError('late accepted')
    print('synthetic ok; sole neighbour still a candidate, never verified identity')
    print('Panda',[(x['camera'],x['status']) for x in sample(Path('r02_h_review/11871ad4ee2f47ea957915665a716703'))])


if __name__=='__main__':controls()
