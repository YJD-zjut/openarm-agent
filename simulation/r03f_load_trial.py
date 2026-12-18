"""Development witnesses, existing supported action space. No model, no online load access."""
import sys
from r03e_prefix import pins,load,replay,fixed,issue,Body,SCENES,config
from r03f_motion import Feedback
from r02_motion_criteria import criteria

class Meter(Body):
    worker_flags=('--fs-load-375',)

def trial(tag):
    pins()
    load(tag)
    b=Meter(config(SCENES[tag],paced=True))
    try:
        s=Feedback(b,'conditional')
        try:
            if tag=='ES10':
                # Match ES16 exactly, including its documented developer target difference.
                fixed(s,tag,reference='current_state',offset=criteria(None)['position_m'])
            elif tag=='ES09':
                # Stop at first landing only. No FS02 hold or release.
                z,high=replay(s,tag)
                s.source='deterministic'
                issue(s,'down','lower_until_support',xyz_m=[*high[:2],z],yaw_world_rad=0.)
        finally:s.close()
    finally:b.close()
if __name__=='__main__':trial(sys.argv[1])
