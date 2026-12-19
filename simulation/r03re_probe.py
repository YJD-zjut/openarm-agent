"""Fresh deterministic empty-hand controls. Not a policy or an autonomous trial."""
from r03f_open import OpenTrial,Meter,pins,config
from r03re_window import FLAG,check_worker
from r03e_prefix import issue
import sys

class Continuous(Meter):
    worker_flags=(FLAG,)

class Uncapped(OpenTrial):
    def __init__(self,b,variant):
        check_worker(b)
        super().__init__(b,variant)
        self.actor_limit=self.limit=None
        self.deadline=float('inf')

def probe(s,open_steps):
    s.source='deterministic'
    s.event('re_window',continuous=open_steps,scenario='E02')
    issue(s,'approach','move',frame='world',xyz_m=[.0886,.039,.12],yaw_world_rad=0)
    def wait_until(end):
        while s.current()['steps']<end:
            n=s.current()['steps']
            issue(s,'hold'+str(n),'maintain_pose',reference='last_target',steps=min(54,end-n))
    wait_until(317)
    r=s.actor('advance','move',dict(frame='world',xyz_m=[.0886,.039,.13],yaw_world_rad=0))
    print('advance',r['status'],r.get('reason'),s.current()['steps'],flush=True)
    if not open_steps:
        if r['status']!='not_started' or r['reason']!='insufficient_segment_budget':
            raise RuntimeError('unexpected fixed result')
        return
    if r['status']!='motion_completed' or s.unknown or s.current()['locked']:
        raise RuntimeError('advance incomplete')
    wait_until(1001)
    issue(s,'after','move',frame='world',xyz_m=[.0886,.039,.14],yaw_world_rad=0)

if __name__=='__main__':
    tag=sys.argv[1]
    pins()
    opened={'RE01':False,'RE02':True}[tag]
    b=(Continuous if opened else Meter)(config('E02',paced=True))
    try:
        s=(Uncapped if opened else OpenTrial)(b,'conditional')
        try:probe(s,opened)
        finally:s.close()
    finally:b.close()
