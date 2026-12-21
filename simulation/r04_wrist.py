"""R04-05. Isolated empty-hand physical controls. No policy or automatic retry."""
import sys
from math import pi
from r03g_probe import control
from r03g2 import Session

GOAL=[.0207,.086,.12]
AXES=dict(approach_world=[0,0,-1],closing_world=[0,1,0])
CASES={'R04S21':[None], 'R04S22':[pi/2,None], 'R04S23':[-pi/2,None], 'R04S24':[0.]}


def run(s,tag):
    s.source='deterministic'
    for j,yaw in enumerate(CASES[tag]):
        pose=dict(orientation=AXES) if yaw is None else dict(yaw_world_rad=yaw)
        a=dict(frame='world',xyz_m=GOAL,**pose)
        if s.actor(f'obs{j}','observe',{})['status']!='read':raise RuntimeError('observation')
        preview=s.actor(f'preview{j}','preview_move',a)
        if preview['status']!='read':raise RuntimeError('preview')
        s.event('wrist_prediction',reference=preview['ref'],prediction=preview['prediction'])
        r=s.actor(f'drive{j}','execute_plan',{'ref':preview['ref']})
        x=s.current()
        s.event('wrist_result',status=r['status'],step=x['steps'],eef=x['eef'],quat=x['quat'])
        print(tag,j,r['status'],x['steps'],x['eef'],flush=True)
        if s.unknown or x['locked'] or r['status']!='motion_completed':break


if __name__=='__main__':control(sys.argv[1],run,Session,scene='R04A')
