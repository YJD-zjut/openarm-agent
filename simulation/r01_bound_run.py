"""Replay developer measurements, never runs a model."""
import sys,json,time,cv2
from pathlib import Path
from bridge11 import Arm
from r01_reconcile import REV, digest
from r01_session import Session


class Witness(Arm):
    isolated_r01=True
    audit_revision=REV
    worker_flags=('--r01-isolated',)
    center=None

    def dispatch_checked(self,ex,cmd,start):
        self.frame([[ex,REV],self.center,cmd])
        p=json.loads(str(self.data['boundary']))
        if (p['execution']!=ex or p['revision']!=REV or p['command_hash']!=digest(cmd) or
                p['steps']!=int(self.data['steps'])-start or
                p['status'] not in ('unknown','interrupted','segment_finished') or
                (p['status']=='interrupted' and not str(self.data['error']))):
            raise RuntimeError('receipt mismatch')
        return p


def run(key,label):
    root=Path('../../R01')
    src=json.loads((root/'lift08/release'/((key if key!='jaw' else '3302-0')+'.json')).read_text())
    t=time.monotonic()
    with (root/'audit2'/(label+'.json')).open('x') as out:
        a=Witness(dict(fixture14=src['key'],initial=0))
        row=dict(key=key,run=a.run.name,results=[])
        try:
            s=Session(a,'bound-witness','deterministic')
            if key=='jaw':
                actions=[('gripper',dict(command=c)) for c in ('close','open')]
            else:
                a.snap=s.snapshot['snapshot_id']
                cv2.setRNGSeed(0)
                obj=a.measure('agentview',src['target'].replace('_',' '),src['box'],a.snap)
                option=a.preview(obj['id'])['options'][0]
                if label=='fixed' and key=='3502-1':option=src['preview']['options'][0]
                a.center=option['contact_m']
                row.update(box=src['box'],option=option,source_type=type(option['yaw_rad']).__name__)
                x,y,z=a.center
                def move(h):
                    return 'move',dict(frame='world',xyz_m=[x,y,h],yaw_world_rad=option['yaw_rad'])
                close=('gripper',dict(command='close'))
                actions=[move(z+.085),move(z),close,move(z+.085),close]
                if label=="release":actions=actions[:3]+[("gripper",dict(command="open"))]
            for i,(name,args) in enumerate(actions):
                wire=json.dumps(args,allow_nan=False)
                r=s.call(str(i),name,json.loads(wire),s.current()['id'])
                row['results'].append([wire,r])
                if r['status']!='motion_completed':
                    before=a.i
                    row['retry']=s.call('probe',name,json.loads(wire),s.current()['id'])
                    assert a.i==before and row['retry']['status']!='motion_completed'
                    break
            s.close()
        finally:
            a.close()
            row.update(steps=int(a.data['steps']),elapsed=time.monotonic()-t)
            json.dump(row,out,default=float)
            print(key,row['steps'],[(r['status'],r['reason']) for _,r in row['results']])

if __name__=='__main__':run(*sys.argv[1:])
