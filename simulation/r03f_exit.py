"""Blue only, developer suffix. Assert confirmed contact evidence before a new release."""
from r03f_touch import Meter,pins,load,config,Feedback,replay
from r03f_evidence import events,root

class Probe(Meter):
    worker_flags=('--fs-precision-375',)

def run(s):
    hist=events('FS30')
    if hist[-1]['kind']!='end' or hist[-1]['locked'] or hist[-1]['unknown']:raise RuntimeError('source')
    z,high=replay(s,'ES10')
    s.source='deterministic'
    path='evaluation/trace.jsonl'
    def act(cid,name,**args):
        r=s.actor(cid,name,args)
        print(cid,r['status'],r.get('reason'),flush=True)
        return r['status']=='motion_completed' and not s.unknown and not s.current()['locked']
    if not act('touch','lower_until_support',xyz_m=[*high[:2],z],yaw_world_rad=0.):return
    if (s.arm.run/path).read_bytes()!=(root/'FS30'/path).read_bytes():raise RuntimeError('changed')
    if not s.current()['contact_checks']['supported']:return
    if not act('release','gripper',command='open'):return
    if not s.current()['contact_checks']['empty']:return
    if not act('retreat','move',frame='world',xyz_m=high,yaw_world_rad=0.):return
    act('tail','maintain_pose',reference='last_target',steps=12)

if __name__=='__main__':
    pins()
    load('ES10')
    b=Probe(config('E02',paced=True))
    try:
        s=Feedback(b,'conditional')
        try:run(s)
        finally:s.close()
    finally:b.close()
