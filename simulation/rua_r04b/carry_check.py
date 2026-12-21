"""FK object motion in hand frame at sampled times, never shown to policy."""
from pathlib import Path
import sys,json,os
import numpy as np
from backend import fk
from model import make,mj
from plan import PADS
from scipy.spatial.transform import Rotation
j=Path(os.environ['R04_OUTPUT'])
p=Path((j.parent/'R04M-RB43C/log').read_text().splitlines()[-1])
read=lambda name:json.loads((p/(name+'.json')).read_bytes())
m=make(read('config'));d=mj.MjData(m)
trace=np.load(p/'physics.npz')
layout=read('layout');ops=read('operations')
lift,=[r for r in read('stages') if r['label']=='lift']
table=[];contacts=set();fingers=[]
for t,q,pairs in zip(trace['time'],trace['qpos'],read('contacts'),strict=True):
    d.qpos[:]=q;mj.mj_forward(m,d)
    tool=fk(d)
    i=layout['block1']
    center=q[i:i+3]
    pos=tool[:3,:3].T@(center-tool[:3,3])
    R=tool[:3,:3].T@Rotation.from_quat(np.roll(q[i+3:i+7],-1)).as_matrix()
    names={x for pair in pairs if 'block1' in pair for x in pair}
    contacts.update(x for pair in pairs if 'block0' in pair for x in pair)
    other=q[layout['block0']:layout['block0']+3]
    table.append([float(t),*pos,*Rotation.from_matrix(R).as_quat(),*other,center[2]])
    fingers.append(PADS<=names and 'front_table' not in names)
a=np.array(table);t=a[:,0]
print('neighbour',contacts)
for name,mask in [('all',t>=t[40]),('before', (t>=t[40])&(t<=.45)),('after',t>=.45)]:
    x=a[mask,8:11]
    motion=np.linalg.norm(x-x[0],axis=1)
    print(name,round(t[mask][motion.argmax()],4),np.round((x[-1]-x[0])*1000,4),motion.max()*1000)
for name,mask in [('lift',(t>=lift['initial_time'])&(t<=lift['finished_time'])),
                  ('free_lift',(t>=lift['initial_time'])&(t<=lift['finished_time'])&np.array(fingers)),
                  ('final',t>=lift['finished_time'])]:
    x=a[mask,1:4]
    R=Rotation.from_quat(a[mask,4:8])
    print(name,len(x),t[mask][0],t[mask][-1],(a[mask,-1][-1]-a[mask,-1][0])*1000,
        np.linalg.norm(x-x[0],axis=1).max()*1000,np.rad2deg((R[0].inv()*R).magnitude()).max())
np.savetxt(j/'fk.tsv',a,delimiter='\t',header='t rel_xyz_m rel_xyzw neighbour_xyz_m cube_z_m')
