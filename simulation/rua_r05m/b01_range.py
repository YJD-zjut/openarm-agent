"""A17 paired kinematic continuum and loaded-path controls on scratch data."""
from rua_r05m.b01 import *
from model import make
from plan import Planner,mj

a=json.loads((out.parent/'M04-B01A/audit.json').read_bytes())
m=make(read('config.json'))
d=mj.MjData(m)
d.qpos[:]=a['qpos']
mj.mj_forward(m,d)
T=fk(d)
p=Planner(m)
p.allowed='block0'
p.payload=a['addr'],np.array(a['rel'])
seed=d.qpos[9:16].copy()
h=a['height']
chain=d.xanchor[9:16].copy()
print('anchors',chain,'tcp',T[:3,3],'table',table,axes,half,flush=True)
rows=[]
for x,y in [(.5,0),(.6,.1),(.33,-.12),(.3,-.09),(.28,-.2),(.36,-.18),(.38,-.12),(.4,-.12),(.42,-.12),(.44,-.12),(.46,-.12),(.48,-.12),(.5,-.12),(.36,0),(.4,0),(.44,0)]:
    xy=np.array([x,y])
    surface=table+axes[:,2]*half[2]
    z=surface[2]-np.dot(axes[:2,2],xy-surface[:2])/axes[2,2]
    log=[]
    route=routes(m,d,T[:3,:3],xy,z,seed,p,log,h)
    row=dict(x=x,y=y,plane=z,table_local=(axes.T@(np.r_[xy,z]-table)).tolist(),original=log,probes=[])
    rows.append(row)
    for offset in [.071,.041,.011,-.01055]:
        goal=pose([x,y,z+h+offset],T[:3,:3])
        wrist=goal[:3,3]+T[:3,:3]@(T[:3,:3].T@(chain[-1]-T[:3,3]))
        margin=np.linalg.norm(wrist-chain[0])-np.linalg.norm(np.diff(chain,axis=0),axis=1).sum()
        q=p.ik(goal,seed)
        row['probes'].append([offset,margin,q is not None])
    print(x,y,log[-1]['result'],np.round(row['probes'],4).tolist(),flush=True)
    (out/'audit.json').write_text(json.dumps(dict(anchors=chain.tolist(),tcp=T.tolist(),table=table.tolist(),axes=axes.tolist(),half=half.tolist(),rows=rows),indent=2))
