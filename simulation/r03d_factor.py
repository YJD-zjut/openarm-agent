"""Developer-only registered XY/Z cross. Never exposed to the model."""
import json,sys
from pathlib import Path
from r03d_place import Place,Body,pins

def command(tag):
    return json.loads(Path('r03c_data',tag+'.json').read_bytes())['commands'][1]['cmd']

def crossed(mode):
    a,b=map(command,('D29','D14-1'))
    assert dict(a,xyz=b['xyz'])==b and a['quat']==[1.,0.,0.,6.123233995736766e-17]
    xy,z={'xy':(b,a),'z':(a,b),'both':(b,b)}[mode]
    return dict(frame='world',xyz_m=xy['xyz'][:2]+z['xyz'][2:],yaw_world_rad=0.,motion_criteria=a['motion_criteria'])

def test(s,mode):
    s.source='deterministic'
    a=crossed(mode)
    def step(k,n,args):
        r=s.actor(k,n,args)
        print(k,n,r['status'],s.current()['steps'],flush=True)
        return r['status']=='motion_completed' and not s.unknown and not s.current()['locked']
    assert (s.arm.run/'evaluation/trace.jsonl').read_bytes().splitlines()==Path('r03c_data/D29/evaluation/trace.jsonl').read_bytes().splitlines()[:10]
    if not step('approach','move',a):return
    if not step('jaw','gripper',dict(command='close')):return
    f=s.current()['contact_checks']
    if f['empty'] or not f['opposed_recent']:return
    lift=dict(a,xyz_m=a['xyz_m'][:2]+[a['xyz_m'][2]+.08])
    if step('lift','move',lift):step('hold','maintain_pose',dict(reference='last_target',steps=12))

if __name__=='__main__':
    pins()
    b=Body(dict(fixture14=4102,initial=0,r02_hand=True,r03=True,r03d_close='measured',r03d_support='table_anchor'))
    try:
        s=Place(b,'conditional')
        try:test(s,sys.argv[1])
        finally:s.close()
    finally:b.close()
