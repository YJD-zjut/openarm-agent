"""S01 paired empty-hand diagnostic, no model and no task-score revision."""
import json,sys
from r02_fixed import Body,Local
from r01_a11 import pins
from r02_root6_test import config

def run(profile,condition="same"):
    if condition not in ("same","change"):raise ValueError(condition)
    if profile not in ('default','fine'):raise ValueError(profile)
    cfg=dict(config)
    if profile=='fine':cfg['r02_motion_criteria']={'position_m':.001,'rotation_rad':.045}
    pins()
    body=Body(cfg)
    try:
        s=Local(body,'S5')
        try:
            s.source='deterministic'
            args=dict(frame='world',xyz_m=[.032,-.058,.228],yaw_world_rad=0.)
            s.event('s01_protocol',profile=profile,condition=condition,goal=args,request_only=True)
            # Distinct explicit correction opportunities; no hidden auto-retry.
            for i in range(3):
                if condition=='change' and i==1:args=dict(args,xyz_m=[.032,-.058,.278])
                r=s.actor('precision'+str(i),'move',args)
                print(json.dumps(dict(profile=profile,index=i,result=r)),flush=True)
                if r['status'] not in ('motion_completed','partial') or s.unknown:break
        finally:s.close()
    finally:body.close()
if __name__=='__main__':run(*sys.argv[1:])
