"""Paired explicit world goals. No hidden changes to the physical state."""
import time,sys
from r02_joint import (pins,Body,Local,config,lineage,Path,XYZ,Conditions,SHA,task,trial,direct_next)

def pair(arm,condition,*,expanded=False):
    if arm not in (('E0','E1','E2','E3') if expanded else ('E0','E2','E3')) or condition not in ('same','change'):
        raise ValueError
    pins()
    family=lineage(Path('runs/cross14'),3502)['family']
    goals=[XYZ,XYZ if condition=='same' else [XYZ[0],XYZ[1],.278]]
    body=Body(config)
    try:
        s=Local(body,'S5')
        try:
            s.event('pair',comparison=arm,condition=condition,goals=goals,family=family)
            if arm=='E2':
                s.source='deterministic'
                for i,g in enumerate(goals):
                    s.event('stage',index=i,state=s.current())
                    p=direct_next(dict(frame='world',xyz_m=g,yaw_world_rad=0),s.current(),
                        position_tolerance_m=.002,rotation_tolerance_rad=.045)
                    s.event('rule',proposal=p)
                    if p['choice']=='propose':
                        r=s.actor('rule'+str(i),'move',p['args'])
                        if r['status']!='motion_completed': return
            else:
                path='r02_evidence/frozen_e1.json' if expanded else 'r02_evidence/frozen.json'
                key='0e58756d1a9c2ee8ee05cfd4a4b40206d08c42e2730eac9000d76fef8fee4a29' if expanded else SHA
                trial(s,task(goals[0]),time.monotonic()+900,followup_tasks=[task(goals[1])],
                    core_request=dict(arm=arm,session=s.log.id,family=family,
                        conditions=Conditions('Panda.sim','OSC','world'),
                        memory=Path(path).read_bytes() if arm in ('E1','E3') else None,
                        memory_sha256=key if arm in ('E1','E3') else None))
            s.event('pair_end',state=s.current())
        finally:
            s.close()
    finally:
        body.close()

if __name__=='__main__':
    pair(*sys.argv[1:])
