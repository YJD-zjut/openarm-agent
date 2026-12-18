"""Developer-only paired D37 control, never invoked by the Agent."""
import json,sys,time
from pathlib import Path
from r03d_sense import Sense,Body,pins
from r03d_task import evaluate

def probe(s,n):
    if n not in (1,2):raise ValueError('prefix')
    root=Path('r03c_data/D37')
    raw=json.loads(root.with_suffix('.json').read_bytes())
    def issue(i,name,args):
        r=s.actor('probe'+str(i),name,args)
        print(i,name,r['status'],s.current()['steps'],flush=True)
        return r['status']=='motion_completed' and not s.unknown and not s.current()['locked']
    s.source='replay'
    for i in range(1,n+1):
        cmd=raw['commands'][i]['cmd']
        assert cmd['quat']==[1.,0.,0.,6.123233995736766e-17]
        args=dict(frame='world',xyz_m=cmd['xyz'],motion_criteria=cmd['motion_criteria'],yaw_world_rad=0.)
        if not issue(i,'move',args):return
    def trace(p):return (p/'evaluation/trace.jsonl').read_bytes().splitlines()
    end=raw['commands'][n]['end']
    if len(trace(s.arm.run))!=end or trace(s.arm.run)!=trace(root)[:end]:
        raise RuntimeError('prefix mismatch')
    s.source='deterministic'
    if not issue('jaw','gripper',dict(command='close')):return
    if not s.current()['contact_checks']['opposed_recent']:return
    lift=list(cmd['xyz'])
    lift[2]+=.08
    if not issue('lift','move',dict(args,xyz_m=lift)):return
    if issue('hold','maintain_pose',dict(reference='last_target',steps=12)):
        evaluate(s,'K1',time.monotonic()+120)

if __name__=='__main__':
    pins()
    b=Body(dict(fixture14=4102,initial=0,r02_hand=True,r03=True,r03d_close='measured',r03d_support='table_paced'))
    try:
        s=Sense(b,'conditional')
        try:probe(s,int(sys.argv[1]))
        finally:s.close()
    finally:b.close()
