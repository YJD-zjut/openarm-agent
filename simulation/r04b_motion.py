"""B-S06 isolated developer comparisons only. No policy or evaluator input."""
import sys
from scipy.spatial.transform import Rotation
from r03e_prefix import issue,replay
from r03g_probe import control,prefix
from r04b_session import Session

def probe(s,tag):
    s.source='deterministic'
    if tag in ('R04S211','R04S212'):
        tilt=.08 if tag=='R04S211' else -.08
        prefix(s,4,tilt)
        s.source='deterministic'
        state=s.current()
        if not state['contact_checks']['opposed_recent']:return
        # No lateral transport before the vertical lift. Keep the selected attitude.
        p=list(state['eef']);p[2]+=.06
        q=(Rotation.from_rotvec([0,tilt,0])*Rotation.from_quat([1,0,0,0])).as_quat().tolist()
        issue(s,'rise','move',frame='world',xyz_m=p,orientation={'quat_xyzw':q})
        if s.current()['contact_checks']['supported']:return
        issue(s,'tail','maintain_pose',reference='last_target',steps=12)
        return
    if tag not in ('R04S213','R04S214'):raise ValueError(tag)
    z,high=replay(s,'ES10')
    s.source='deterministic'
    high=[high[0]-.06,*high[1:]]
    issue(s,'transfer','move',frame='world',xyz_m=high,yaw_world_rad=0.)
    # Reuse the earlier goal and tolerance. A separate transit endpoint
    # decelerates before the final descent. Never command a deeper endpoint.
    rise={'R04S213':.004,'R04S214':.002}[tag]
    for i,dz in enumerate((rise,0.)):
        x=s.current()
        if x['contact_checks']['supported'] or x['eef'][2]<=z+dz:break
        issue(s,'land'+str(i),'lower_until_support',xyz_m=[*high[:2],z+dz],
              yaw_world_rad=0.,motion_criteria={'position_m':.0005,'rotation_rad':.045})
    if not s.current()['contact_checks']['supported']:return
    issue(s,'open','gripper',command='open',release_control='zero_increment',release_continuity='supported_open')
    if not s.current()['contact_checks']['empty']:return
    issue(s,'away','move',frame='world',xyz_m=high,yaw_world_rad=0.)
    issue(s,'tail','maintain_pose',reference='last_target',steps=12)

if __name__=='__main__':control(sys.argv[1],probe,Session)
