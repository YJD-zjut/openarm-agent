import mujoco as mj,numpy as np,sys,itertools
from r02e_hand import boxes,relation
m=mj.MjModel.from_xml_path(sys.argv[1]);d=mj.MjData(m)
for q in (0,.01,.035):
 d.qpos[:7]=m.qpos0[:7]+q*6
 d.qpos[7:9]=[q,-q]
 mj.mj_forward(m,d)
 h=boxes(m,d)
 assert len(h['boxes'])==5
 for j,b in enumerate(h['boxes']):
  i=next(k for k,id in enumerate(m.geom_bodyid) if m.body(id).name==b['link'] and (m.geom_contype[k] or m.geom_conaffinity[k]))
  for sign in itertools.product((-1,1),repeat=3):
   p=d.geom_xpos[i]+d.geom_xmat[i].reshape(3,3)@(m.geom_aabb[i,:3]+m.geom_aabb[i,3:]*sign)
   assert relation(h,p)['distance_to_each_box_m'][j]<1e-12
 assert min(relation(h,[5,5,5])['distance_to_each_box_m'])>1
 try:relation(h,[0,0,float('nan')])
 except ValueError:pass
 else:raise AssertionError
 print(q,len(h['boxes']),'bounds OK')
