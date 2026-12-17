"""Same explicit goal, separate runs, single historical residual only."""
import sys,time,json
from pathlib import Path
from r02_position import Body,Local,pins,trial,task
from r02_root6_test import config
from r02_core_split import lineage
from r02_core_memory import Conditions
from r02_core_baseline import direct_next

SHA='658df7c9cf49d184ceb3ab33c1fbd39378acdc59f07e25fec59594c93fc2f3e1'
XYZ=[.032,-.058,.228]

def run(arm):
    if arm not in ('E0','E2','E3'):
        raise ValueError('unauthorized memory scope')
    pins()
    root=Path('runs/cross14')
    family=lineage(root,3502)['family']
    assert family!=lineage(root,4102)['family']
    body=Body(config)
    try:
        s=Local(body,'S5')
        try:
            args=dict(frame='world',xyz_m=XYZ,yaw_world_rad=0)
            s.event('joint_protocol',comparison=arm,family=family,goal=args)
            if arm=='E2':
                s.source='deterministic'
                for i in range(20):
                    proposal=direct_next(args,s.current(),position_tolerance_m=.002,
                                         rotation_tolerance_rad=.045)
                    s.event('rule',proposal=proposal)
                    if proposal['choice']=='stop':
                        break
                    r=s.actor('direct'+str(i),'move',proposal['args'])
                    if r['status']!='motion_completed' or r['actual_steps']==0:
                        break
            else:
                trial(s,task(XYZ),time.monotonic()+900,core_request=dict(
                    arm=arm,session=s.log.id,family=family,conditions=Conditions('Panda.sim','OSC','world'),
                    memory=Path('r02_evidence/frozen.json').read_bytes() if arm=='E3' else None,
                    memory_sha256=SHA if arm=='E3' else None))
            s.event('joint_end',state=s.current())
        finally:
            s.close()
    finally:
        body.close()

if __name__=='__main__':
    run(sys.argv[1])
