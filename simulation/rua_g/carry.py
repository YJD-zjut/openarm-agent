"""A07 offline planner checks. Never integrate or authorize. Synthetic conflicts are controls."""
import numpy as np
import mujoco as mj
from model import WS, read, make, pose
from plan import Planner, fk, PADS, contact_name
if not __debug__: raise RuntimeError("assertions required")
r=WS/'FM-01'
p=r/'runs'/read(r/'ledger.json')['A07']['folder']
m=make(read(p/'config.json'))
a=np.load(p/'physics.npz')
q=a['qpos']
i=int(q[:,20].argmax())
d=mj.MjData(m)
d.qpos[:]=q[i]
mj.mj_forward(m,d)
touch={contact_name(m,g) for c in d.contact if m.geom('block0').id in c.geom for g in c.geom}
assert touch==PADS|{'block0'}
b=d.body('object0')
rel=np.linalg.inv(fk(d))@pose(b.xpos,b.xmat.reshape(3,3))
planner=Planner(m)
planner.allowed='block0'
planner.payload=(18,rel)
path=q[i-1:i+2,9:16]
assert len(path)==3 and np.any(np.ptp(path,axis=0)>0)
print('recorded peak',i,a['time'][i],q[i,20],sorted(touch))
def probe(label,pairs):
    bad=planner.check(d,path)
    print(label,sorted(set((x,y) for x,y,_ in bad)))
    assert pairs(bad)
probe('local sweep',lambda bad:not bad)
planner.allowed='block1'
probe('wrong identity',lambda bad:any(x=='block0' and y in PADS for x,y,_ in bad))
planner.allowed='block0'
d.qpos[25:28]=q[i,18:21]
probe('overlapping neighbour',lambda bad:any({x,y}=={'block0','block1'} for x,y,_ in bad))
d.qpos[:]=q[i]
for depth in (.0005,.003):
    offset=rel.copy()
    table=m.geom('front_table')
    bottom=m.geom('block0').size[2]
    offset[:3,3]+=fk(d)[:3,:3].T@[0,0,d.geom('front_table').xpos[2]+table.size[2]+bottom-depth-q[i,20]]
    planner.payload=(18,offset)
    for support in [False,True]:
        planner.support=support
        probe(('support',depth,support),lambda bad:any(x=='payload' for x,y,_ in bad)==(not support or depth>.0015))
assert (q[i]==d.qpos).all() and d.time==0
