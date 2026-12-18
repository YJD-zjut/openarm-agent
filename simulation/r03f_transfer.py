"""EXP01-F1. Single confirmed prefix per new instance; no forced release."""
import sys
from r03e_prefix import replay,issue,run
from r03f_motion import Feedback

def probe(s,tag):
    z,high=replay(s,tag)
    s.source='deterministic'
    assert s.last_motion['xyz']==high
    issue(s,'down','lower_until_support',xyz_m=[*high[:2],z],yaw_world_rad=0.)
    x=s.current()
    old=s.actor('stale','maintain_pose',dict(reference='last_target',steps=12))
    assert old['status']=='not_started' and old['reason']=='hold_reference_unavailable'
    assert s.current()==x and not s.unknown
    issue(s,'here','maintain_pose',reference='current_state',steps=12)

if __name__=='__main__':
    run(sys.argv[1],probe,paced=True,session=Feedback)
