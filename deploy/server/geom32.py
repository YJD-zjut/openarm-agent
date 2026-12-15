"""Independent post-run basket apertures from inward collision planes."""
from oracle13 import *
from pathlib import Path
import json,sys
p=Path(sys.argv[1]);scene=Path(sys.argv[2])
trace=list(map(json.loads,(p/'evaluation/trace.jsonl').read_text().splitlines()))
env=OffScreenRenderEnv(bddl_file_name=str((scene/'task.bddl').resolve()),camera_heights=384,camera_widths=384,camera_depths=True)
try:
 env.seed(101);env.reset();e=env.env;m=e.sim.model;d=e.sim.data
 def geometry(i):
  env.set_init_state(np.array(trace[i-1]['state']))
  b=e.obj_body_id['basket_1'];pos=d.body_xpos[b];rot=d.body_xmat[b].reshape(3,3)
  obj=d.body_xpos[e.obj_body_id['orange_juice_1']]
  planes=[]
  for g in range(m.ngeom):
   if m.geom_bodyid[g]!=b or m.geom_group[g]!=0 or m.geom_type[g]!=6:continue
   j=m.geom_size[g].argmin()
   n=rot.T@d.geom_xmat[g].reshape(3,3)[:,j]
   if abs(n[2])>.5:continue
   center=rot.T@(d.geom_xpos[g]-pos)
   if n@center<0:n=-n
   planes.append((n,float(n@center-m.geom_size[g,j])))
  assert len(planes)==4,planes
  # Opposing walls meet near local z=0.14 m. Intersect horizontal section.
  pts=[]
  for k,(n,h) in enumerate(planes):
   for v,r in planes[k+1:]:
    A=np.array([n[:2],v[:2]])
    if abs(np.linalg.det(A))<.5:continue
    xy=np.linalg.solve(A,[h-.14*n[2],r-.14*v[2]])
    pts.append(pos+rot@np.r_[xy,.14])
  assert len(pts)==4
  q=rot.T@(obj-pos);q[2]=.14
  return dict(center=np.mean(pts,axis=0).tolist(),corners=np.array(pts).tolist(),object=obj.tolist(),margin_mm=min(float(h-n@q)/np.linalg.norm(n[:2]) for n,h in planes)*1000)
 print('GEOM',json.dumps(dict(held=geometry(104),final=geometry(len(trace)))))
finally:env.close()
