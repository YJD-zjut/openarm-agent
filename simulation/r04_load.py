"""Developer-only ES10 matched lowering witnesses, not an agent macro."""
import sys
from r03g_probe import control
from r03e_prefix import issue, replay
from r04_workspace import Workspace


def run(s, tag):
    offsets = {'R04S75':[0.], 'R04S76':[.012,.009,.006,.003,0.],
               'R04S73':[-.002], 'R04S74':[.012,.009,.006,.003,0.,-.002],
               'R04S71':[0.], 'R04S72':[.012,.009,.006,.003,0.]}[tag]
    z, high = replay(s,'ES10')
    s.source = 'deterministic'
    s.event('load_probe',tag=tag,offsets=offsets)
    for i,off in enumerate(offsets):
        state = s.current()
        if state['contact_checks']['supported']:
            break
        if z+off >= state['eef'][2]:
            continue
        option={}
        if tag in ('R04S75','R04S76') and off==0.:
            option['motion_criteria']=dict(position_m=.0005,rotation_rad=.045)
        issue(s,'lower'+str(i),'lower_until_support',xyz_m=[*high[:2],z+off],yaw_world_rad=0.,**option)
    if not s.current()['contact_checks']['supported']:
        return
    issue(s,'open','gripper',command='open',release_control='zero_increment',
          release_continuity='supported_open')
    if not s.current()['contact_checks']['empty']:
        return
    issue(s,'withdraw','move',frame='world',xyz_m=high,yaw_world_rad=0.)
    issue(s,'tail','maintain_pose',reference='last_target',steps=12)


if __name__=='__main__':
    control(sys.argv[1],run,Workspace)
