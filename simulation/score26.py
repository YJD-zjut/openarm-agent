"""Privileged offline poses only. Never imported by execution."""
from oracle13 import OffScreenRenderEnv
from scipy.spatial.transform import Rotation
from pathlib import Path
import numpy as np,json,sys
R=Path('runs')
def score(i):
 env=OffScreenRenderEnv(bddl_file_name=str(R/'cross14'/str(i)/'task.bddl'),camera_heights=384,camera_widths=384,camera_depths=True)
 try:
  env.seed(101);env.reset()
  e=env.env
  def poses(t):
   env.sim.set_state_from_flattened(np.array(t['state']));env.sim.forward()
   a,b=[e.obj_body_id[n+'_1'] for n in ('alphabet_soup','tomato_sauce')]
   return e.sim.data.body_xpos[a].copy()*1000,e.sim.data.body_xpos[b].copy()*1000,e.sim.data.body_xmat[a].copy().reshape(3,3)
  for f in sorted(R.glob(str(i)+'_*.json')):
   r=json.loads(f.read_text());p=R/r['run']/'evaluation'
   t=list(map(json.loads,(p/'trace.jsonl').read_text().splitlines()))
   assert len(t)==r['end']['steps']
   a,b,q=poses(t[9])
   last=[poses(v) for v in t[-5:]]
   x,y,m=last[-1];dx,dy,dz=x-a
   rot=np.degrees(Rotation.from_matrix(m@q.T).magnitude())
   other=np.linalg.norm(y-b)
   spread=np.max([np.linalg.norm(u[0]-v[0]) for u in last for v in last])
   ok=bool(r['status']=='done' and abs(dx-100)<=15 and abs(dy)<=15 and rot<=15 and spread<=3 and other<=10)
   print(json.dumps(dict(key=f.stem,ok=ok,dx=dx,dy=dy,dz=dz,rot=rot,other=other,spread=spread,steps=len(t),sec=r['sec'],status=r['status'])))
 finally:env.close()
score(int(sys.argv[1]))
