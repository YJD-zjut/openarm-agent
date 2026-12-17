"""Isolated B5 A/B diagnostic; no model, no grasp, no retries."""
import json,sys,time
from pathlib import Path
from r01_first import First
from r01_a11 import Local,pins

class Body(First):
    window46=True
    worker_flags=('--d046-375',)

def run(group):
    if group not in ('A','B'):raise ValueError('invalid group')
    marker=Path('../../R01')/('b5-attempt-'+group)
    with marker.open('x') as f:print(json.dumps(dict(group=group,start=time.time(),code='isolated',max_steps=64 if group=='A' else 118)),file=f)
    expected=pins()
    arm=Body(dict(fixture14=3302,initial=0))
    with marker.open('a') as f:print(arm.run,file=f)
    try:
        session=Local(arm,'S5')
        try:
            current=session.current()
            if current['locked'] or current['steps']!=10 or any(arm.data[k].tolist()!=v for k,v in expected.items()):raise RuntimeError('initial mismatch')
            start=current['eef']
            ratios=[1.] if group=='A' else [.5,1.]
            for index,ratio in enumerate(ratios):
                args=dict(frame='world',xyz_m=[start[0],start[1]-.1*ratio,start[2]],yaw_world_rad=0.)
                result=session.actor('b5-move-'+str(index),'move',args)
                print(json.dumps(dict(group=group,request=args,reply=result),allow_nan=False),flush=True)
                if result['status']!='motion_completed':raise RuntimeError('motion_not_completed')
        finally:session.close()
    finally:arm.close()

if __name__=='__main__':run(sys.argv[1])
