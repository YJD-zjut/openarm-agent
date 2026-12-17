"""Independent B21 first segment tracking diagnostic, no changes to OSC."""
from r03_fixed import inputs,rows
from r03_plan import predict
from r01_shadow import Static
from r02_fixed import Body
from r01_a11 import Local,pins
from pathlib import Path
import json,numpy as np,sys,time

def target():
    return next(x for x in rows(Path('r03_data/pred.jsonl')) if x['group']=='B21' and x['start']==10)

def trace(p):
    return np.array([r['state'] for r in rows(p/'evaluation/trace.jsonl')])

def run(parts):
    assert parts in (1,4)
    pins()
    p=dict(inputs())['B21']
    ref=target()
    b=Body(dict(fixture14=4102,initial=0,r02_hand=True,r03=True))
    try:
        s=Local(b,'S4')
        s.actor_limit=s.limit=10+54*parts
        try:
            t=time.monotonic()
            plan=predict(b.run/'actual.xml',b.data,b.data['arm_q'],ref['cmd'])
            assert plan['end'] and not any(plan['peak'].values())
            assert np.allclose(plan['joints'],ref['pred']['joints'],atol=1e-8,rtol=0)
            fk=Static(b.run/'actual.xml')
            fk.reset(fk.d.qpos.copy())
            s.event('trajectory',plan=plan,parts=parts)
            for k in range(1,parts+1):
                assert s.current()['contact_checks']['empty'] and not s.current()['locked']
                j=round(k*(plan['samples']-1)/parts)
                xyz=ref['cmd']['xyz'] if k==parts else fk.fk(np.array(plan['joints'][j]))[0].tolist()
                r=s.actor('point'+str(k),'move',dict(frame='world',xyz_m=xyz,yaw_world_rad=0.))
                print(j,r['status'],s.current()['steps'])
                if r['status']!='motion_completed' or s.unknown:break
            if parts==1:np.testing.assert_allclose(trace(b.run),trace(p)[:47],atol=1e-10,rtol=0)
            print('elapsed',time.monotonic()-t)
        finally:s.close()
    finally:b.close()
if __name__=='__main__':run(int(sys.argv[1]))
