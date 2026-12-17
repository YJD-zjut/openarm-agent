"""Reconstruct fixed finger geometry from recorded site basis and pad centres.
Only mj_forward, no integration. No replay or physical-safety inference.
"""
import gzip,json
from pathlib import Path
import numpy as np
import mujoco as mj
ROOT=Path('r02_evidence/S02-source')

def inspect(case):
 p=ROOT/case
 xml=p/'actual.xml.gz'
 # Assets use absolute paths in the archived, compiled XML, kept unchanged.
 m=mj.MjModel.from_xml_string(gzip.decompress(xml.read_bytes()).decode())
 d=mj.MjData(m);mj.mj_forward(m,d)
 site=m.site('gripper0_grip_site').id
 z=d.site_xmat[site].reshape(3,3)
 rel={g:(z.T@d.geom_xmat[g].reshape(3,3),z.T@(d.geom_xpos[g]-d.geom_xpos[pad])) for g,pad in [(68,69),(69,69),(71,72),(72,72)]}
 # Check fixed relative geometry under independent robot and finger configurations.
 rng=np.random.default_rng(1901)
 maximum=0.
 for _ in range(12):
  d.qpos[:7]=m.qpos0[:7]+rng.uniform(-.2,.2,7)
  d.qpos[7:9]=rng.uniform(0,.04,2)
  mj.mj_forward(m,d);z=d.site_xmat[site].reshape(3,3)
  for g,pad in [(68,69),(69,69),(71,72),(72,72)]:
   a,b=rel[g]
   maximum=max(maximum,float(np.max(abs(z@a-d.geom_xmat[g].reshape(3,3)))),float(np.max(abs(d.geom_xpos[pad]+z@b-d.geom_xpos[g]))))
 assert maximum<1e-12,maximum
 rows=[json.loads(l) for l in gzip.decompress((p/'evaluation__a11.jsonl.gz').read_bytes()).splitlines()]
 i=next(i for i,r in enumerate(rows) if r['error']);r=rows[i]
 z=np.array(r['basis']).reshape(3,3);out=[]
 for pair in r['pairs']:
  g,h,a,b,dist,point,normal,efc=pair
  if a not in (14,15,16,17) and b not in (14,15,16,17):continue
  if a not in (14,15,16,17):g,h,a,b,normal=h,g,b,a,(-np.array(normal)).tolist()
  if g not in rel:
   out.append(dict(geom=g,unknown='not a registered fixed pad geometry'));continue
  side=0 if a in (14,15) else 1
  pad=np.array(r['pads'][side]);rotation,offset=rel[g]
  center=pad+z@offset;axes=z@rotation
  local=axes.T@(np.array(point)-center)
  box=m.geom_aabb[g];allowance=box[3:]+abs(dist)/2+1e-10
  margin=allowance-abs(local-box[:3]);v=np.array(r['pads'][1-side])-pad
  out.append(dict(geom=g,body=a,other_body=b,world_point=point,local_point=local.tolist(),box_margin_m=margin.tolist(),box_pass=bool(np.all(margin>=0)),between_pads=bool(0<(np.array(point)-pad)@v<v@v),normal_dot=float(np.array(normal)@v)))
 return dict(case=case,execution=r['key'],index=r['index'],fixed_geometry_max_error=maximum,contacts=out)
if __name__=='__main__':
 print(json.dumps([inspect(c) for c in ('J053302','J054102')],indent=2))
