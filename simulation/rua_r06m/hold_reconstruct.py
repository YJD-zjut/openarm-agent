"""Estimate between decimated physics samples; require agreement with actual FK and next recorded state."""
import hashlib,json,os
from pathlib import Path
import mujoco as mj
import numpy as np
from model import make,pose
from plan import fk,Planner
from backend import table,half,axes
from transport08 import routes

out=Path(os.environ['R04_OUTPUT'])
root=Path.home()/'evorua-r06-i03-fixed/simulation/runs/50196b19cf954b949147f46382f3b97b'
def read(f):return json.loads((root/f).read_bytes())
m=make(read('config.json'))
body=read('d0732ee7f13f4f7d80c4a164ab8426c2.body.json')['measurement']
p=root/'physics.npz'
with np.load(p,allow_pickle=False) as a:
    t=a['time'].flatten()
    q,v,u=[a[k] for k in ('qpos','qvel','ctrl')]
def at(i):
    d=mj.MjData(m)
    d.time=t[i]
    d.qpos[:]=q[i]
    d.qvel[:]=v[i]
    d.ctrl[:]=u[i]
    mj.mj_forward(m,d)
    return d

i=int(np.searchsorted(t,body['time_s']))-1
assert t[i]<body['time_s']<t[i+1] and np.array_equal(u[i],u[i+1])
steps=lambda dur:round(dur/m.opt.timestep)
s=at(i)
mj.mj_step(m,s,nstep=steps(body['time_s']-t[i]))
mj.mj_forward(m,s)
end=at(i)
mj.mj_step(m,end,nstep=steps(t[i+1]-t[i]))
T=fk(s)
stats=dict(bracket=t[i:i+2].tolist(),sim=s.time,step=m.opt.timestep,
           original_sha256=hashlib.sha256(p.read_bytes()).hexdigest())
for k,x,y in [('q_next',end.qpos,q[i+1]),('v_next',end.qvel,v[i+1]),
              ('joints',s.qpos[:18],body['joints']['position']),('tcp',T[:3,3],body['tcp_m'])]:
    stats[k]=float(np.max(np.abs(np.subtract(x,y))))
print(stats,flush=True)
(out/'residual.json').write_text(json.dumps(stats,indent=2))
assert abs(s.time-body['time_s'])<1e-9 and max(stats[k] for k in ('q_next','joints','tcp'))<1e-8 and stats['v_next']<1e-6
close,=[x for x in read('stages.json') if x['label']=='close']
j,=np.flatnonzero(abs(t-close['finished_time'])<1e-9)
latch=at(j)
np.testing.assert_allclose(fk(latch),close['actual_tcp'],rtol=0,atol=1e-8)
obj=latch.body('object0')
rel=np.linalg.inv(fk(latch))@pose(obj.xpos,obj.xmat.reshape(3,3))
assert read('layout.json')=={'block0':18}
def preview(xy,h):
    z=surface[2]-np.dot(axes[:2,2],xy-surface[:2])/axes[2,2]
    pl=Planner(m)
    pl.payload=(18,rel.copy())
    pl.allowed='block0'
    pl.explain_sweep=True
    log=[]
    result=routes(m,s,T[:3,:3],xy,z,s.qpos[9:16].copy(),pl,log,h)
    return dict(xy=xy.tolist(),clear=result is not None,checks=log)

surface=table+axes[:,2]*half[2]
checks=[]
for n in (31,32,33,34,35,38,39,53,95):
    r=json.loads(read(f'{n+1}.request.json')['messages'][-1]['content'])
    g=r['geometry']
    h=g['height_parameter_m']
    row=preview(np.array(g['requested_xy']),h)
    row.update(turn=n,matched=(row['clear']==r['nominal_route_found'] and
              [x['result'] for x in row['checks']]==[x['result'] for x in r['checks']]))
    checks.append(row)
    print(n,row['matched'],flush=True)
(out/'controls.json').write_text(json.dumps(checks,indent=2))
assert all(x['matched'] for x in checks)
grid=[]
for x in np.linspace(-.8,.8,5):
    for y in np.linspace(-.8,.8,7):
        grid.append(preview((surface+x*half[0]*axes[:,0]+y*half[1]*axes[:,1])[:2],h))
    (out/'grid.json').write_text(json.dumps(grid,indent=2))
    print(len(grid),sum(x['clear'] for x in grid),flush=True)
