"""Offline counterfactual: compare actual E04 choices to a declared tabletop lattice."""
from pathlib import Path
import sys,json,hashlib
import numpy as np
import mujoco as mj
from scipy.spatial.transform import Rotation
from plan import Planner,fk,pose,PADS
from model import make
from backend import table,axes,half
from transport08 import routes

root=Path(sys.argv[1])
def read(name):return json.loads((root/name).read_bytes())
m=make(read('config.json'))
obj,addr=next(iter(read('layout.json').items()))
assert addr==18 and m.nq==25
def reply(turn):return json.loads(read(f'{turn+1}.request.json')['messages'][-1]['content'])
a=reply(31)
g=a['geometry']
with np.load(root/'physics.npz',allow_pickle=False) as arr:
    q=arr['qpos']
    times=arr['time'].reshape(-1)
r=reply(25)
body=read(r['observation_before']+'.body.json')['measurement']
assert abs(body['time_s']-a['sim_s'])<1e-8
assert all(m.joint(n).qposadr[0]==i for i,n in enumerate(body['joints']['name']))
idx=np.flatnonzero((abs(times-a['sim_s'])<1e-8)&(np.max(abs(q[:,:18]-body['joints']['position']),axis=1)<1e-8))
assert len(idx) and np.max(abs(q[idx]-q[idx[0]]))<1e-8
s=mj.MjData(m)
s.qpos[:]=q[idx[0]]
mj.mj_forward(m,s)
T=fk(s)
np.testing.assert_allclose(T,r['body']['start_tcp'],atol=1e-8,rtol=0)
rel=np.linalg.inv(T)@pose(s.qpos[addr:addr+3],Rotation.from_quat(np.roll(s.qpos[addr+3:addr+7],-1)).as_matrix())
surface=table+axes[:,2]*half[2]
def probe(xy):
    z=surface[2]-np.dot(axes[:2,2],np.array(xy)-surface[:2])/axes[2,2]
    pl=Planner(m)
    pl.payload=(addr,rel.copy())
    pl.allowed=obj
    pl.explain_sweep=True
    log=[]
    found=routes(m,s,T[:3,:3],np.array(xy),z,s.qpos[9:16].copy(),pl,log,g['height_parameter_m'],lower_tcp_above_table=g['high_low_tcp_z'][1]-g['high_low_tcp_z'][0]+g['height_parameter_m']+.071)
    return dict(xy=xy,clear=found is not None,checks=log)
controls=[]
for turn in range(31,45):
    ref=reply(turn)
    assert ref['snapshot_id']==a['snapshot_id']
    test=probe(ref['geometry']['requested_xy'])
    test.update(turn=turn,match=test['clear']==ref['nominal_route_found'],
                same_stages=[x['result'] for x in ref['checks']]==[x['result'] for x in test['checks']])
    controls.append(test)
grid=[]
for u in np.linspace(-.8,.8,5):
    for v in np.linspace(-.8,.8,7):
        point=surface+axes[:,0]*half[0]*u+axes[:,1]*half[1]*v
        grid.append(probe(point[:2].tolist()))
summary=dict(controls=len(controls),matched_clear=sum(x['match'] for x in controls),
    matched_stages=sum(x['same_stages'] for x in controls),grid=len(grid),
    nominal_clear=sum(x['clear'] for x in grid))
print(summary)
Path('map.json').write_text(json.dumps(dict(run=root.name,summary=summary,controls=controls,grid=grid,
    source_index=int(idx[0]),physics_sha=hashlib.sha256((root/'physics.npz').read_bytes()).hexdigest(),
    scope='Developer-only diagnostic. Measured rigid payload transform and default planner clearance; no original registration equivalence, dynamics, permission or model input.'),indent=2))
