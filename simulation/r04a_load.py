"""Same confirmed ES10 grasp. Factor lowering schedule after identical loaded transport."""
import sys
from r03g_probe import control, prefix
from r03e_prefix import issue, replay
from r04_workspace import Workspace


def probe(s, tag):
    s.source='deterministic'
    if tag in ('R04S143','R04S144'):
        # FS55 confirmed approach. Rotate requested tool frame about world Y.
        prefix(s,4,.14 if tag=='R04S143' else -.14)
        if s.current()['contact_checks']['opposed_recent']:
            issue(s,'check','maintain_pose',reference='last_target',steps=12)
        return
    if tag not in ('R04S141','R04S142','R04S145','R04S146'):raise ValueError(tag)
    z,high=replay(s,'ES10')
    s.source='deterministic'
    high=[high[0]-.06,*high[1:]]
    issue(s,'transfer','move',frame='world',xyz_m=high,yaw_world_rad=0.)
    offsets=[] if tag in ('R04S141','R04S145') else [.012,.009,.006,.003]
    for i,dz in enumerate(offsets+[0.]):
        state=s.current()
        if state['contact_checks']['supported']:break
        if z+dz>=state['eef'][2]:continue
        opts={}
        if not dz and tag in ('R04S145','R04S146'):
            opts['motion_criteria']=dict(position_m=.0005,rotation_rad=.045)
        issue(s,'land'+str(i),'lower_until_support',xyz_m=[*high[:2],z+dz],yaw_world_rad=0.,**opts)
    if not s.current()['contact_checks']['supported']:return
    issue(s,'open','gripper',command='open',release_control='zero_increment',
          release_continuity='supported_open')
    if not s.current()['contact_checks']['empty']:return
    issue(s,'away','move',frame='world',xyz_m=high,yaw_world_rad=0.)
    issue(s,'tail','maintain_pose',reference='last_target',steps=12)


if __name__=='__main__':control(sys.argv[1],probe,Workspace)
