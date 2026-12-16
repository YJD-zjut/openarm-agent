"""Developer witness only. Never imported by actor."""
import json,sys,time
from pathlib import Path
import cv2
from bridge11 import Arm
from r01_session import Session
boxes={3302:[[84,142,113,203],[136,193,161,245]],
       3502:[[84,142,113,203],[137,189,163,241]],
       1842:[[82,189,117,259],[206,151,230,197]],
       3501:[[149,129,176,187],[196,217,223,273]]}
def witness(s,row):
    a=s.arm
    a.snap=s.snapshot['snapshot_id']
    cv2.setRNGSeed(0)
    obj=a.measure('agentview',row['target'].replace('_',' '),row['box'],a.snap)
    row.update(obj=obj,preview=a.preview(obj['id']))
    if not row['preview']['options']:return 'no_option'
    o=row['preview']['options'][0]
    x,y,z=o['contact_m']
    def move(h):
        return 'move',dict(frame='world',xyz_m=[x,y,h],yaw_world_rad=float(o['yaw_rad']))
    close=('gripper',dict(command='close'))
    for i,(name,args) in enumerate([move(z+.085),move(z),close,move(z+.085),close]):
        b=s.current()
        res=s.call(str(i),name,args,b['id'])
        row['results'].append(res)
        if res['status']!='motion_completed':return res['status']
        if i==4:row['after']=b['steps']
    return 'complete'
k=int(sys.argv[1]);j=int(sys.argv[2]);t=time.monotonic()
with Path(f'../../R01/lift08/release/{k}-{j}.json').open('x') as f:
    a=Arm(dict(fixture14=k,initial=0))
    row=dict(run=a.run.name,key=k,target=['ketchup','bbq_sauce'][j],results=[],box=[round(v*1000/384) for v in boxes[k][j]])
    try:
        s=Session(a,'developer-witness','deterministic',230)
        try:row['stop']=witness(s,row)
        except ValueError as e:row['stop']=str(e)
        finally:s.close()
    finally:
        a.close();row.update(steps=int(a.data['steps']),elapsed=time.monotonic()-t)
        json.dump(row,f,default=float)
        print(k,j,row.get('stop'),row['steps'])
