"""Fixed opt-in route diagnostics only, not autonomous skill macros."""
import sys
from r03g_probe import control,prefix,move,issue
from r03g_delegate import Delegate,Sweep
def run(s,tag):
    s.source='deterministic'
    s.event('g_control',tag=tag)
    if tag in ('GS07','GS08','GS18','GS19'):
        prefix(s,5)
        p=s.current()['eef'].copy()
        if tag in ('GS07','GS18'):p[0]-=.03
        else:p[2]=.022
        args=move(p)
        route=dict(route='carry',min_tcp_m=[-.052,-.029,-.029],max_tcp_m=[.029,.029,.029])
    elif tag=='GS10':
        args=dict(move([.14,.04,.12]),motion_criteria=dict(position_m=.001,rotation_rad=.045))
        route=dict(route='track')
    else:raise ValueError(tag)
    if s.actor('observe','observe',{})['status']!='read':raise RuntimeError('observation')
    r=s.actor('preview','preview_move',args)
    if r['status']!='read':raise RuntimeError('preview')
    n=s.current()['steps']
    o=s.actor('route','follow_plan',dict(route,ref=r['ref']))
    print(o['status'],o['output'].get('error'),n,s.current()['steps'])
    if tag in ('GS08','GS19') and s.current()['steps']!=n:raise RuntimeError('negative control dispatched')
    if tag=='GS10' and o['status']=='motion_completed':
        for i,k in enumerate((54,54,12)):issue(s,'hold'+str(i),'maintain_pose',reference='last_target',steps=k)
        issue(s,'next','move',**move([.14,.04,.14]))
if __name__=='__main__':control(sys.argv[1],run,Sweep if sys.argv[1] in ('GS18','GS19') else Delegate)
