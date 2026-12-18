"""Paired speed test, same requested pose. New instances stop before release or hold."""
import sys
from r03f_load_trial import Meter
from r03e_prefix import pins,load,config,SCENES,replay
from r03f_motion import Feedback

def run(tag,pace,*,meter=Meter):
    pins()
    load(tag)
    b=meter(config(SCENES[tag],paced={'paced':True,'direct':False}[pace]))
    try:
        s=Feedback(b,'conditional')
        try:
            z,high=replay(s,tag)
            s.source='deterministic'
            r=s.actor('touch','lower_until_support',dict(xyz_m=[*high[:2],z],yaw_world_rad=0.))
            print(r['status'],r.get('reason'),flush=True)
        finally:s.close()
    finally:b.close()
if __name__=='__main__':run(*sys.argv[1:])
