"""Privileged post-hoc audit of B15 point queries and first contact."""
import json
from pathlib import Path
import numpy as np
import mujoco as mj
p=Path('runs/fd49863ae0754da9858f6c5730cd5486')
m=mj.MjModel.from_xml_path(str(p/'actual.xml'));d=mj.MjData(m)
r=json.loads((p/'evaluation/trace.jsonl').read_text().splitlines()[9])['state']
d.qpos[:]=r[1:1+m.nq];mj.mj_fwdPosition(m,d)
packet=np.load(p/'1.npz',allow_pickle=False);out=[]
for turn in (1,2,3):
 for call in json.load(open(p/f'{turn}.response'))['choices'][0]['message']['tool_calls']:
  a=json.loads(call['function']['arguments']);x,y=a['x'],a['y'];k=packet[a['camera']+'_K'];t=packet[a['camera']+'_T'];ids=np.empty(1,np.int32)
  v=t[:3,:3]@np.linalg.solve(k,np.array([x,y,1.]));dist=mj.mj_ray(m,d,t[:3,3].copy(),v,np.array([0,1,1,1,1,1],np.uint8),1,-1,ids)
  out.append(dict(camera=a['camera'],turn=turn,pixel=[x,y],body=m.body(m.geom_bodyid[ids[0]]).name if ids[0]>=0 else None))
rows=[json.loads(l) for l in (p/'evaluation/a11.jsonl').read_text().splitlines()]
contact=next((r for r in rows if r.get('error')),None)
if contact is not None:print(json.dumps(dict(queries=out,first_error=contact),ensure_ascii=False))
else:print(json.dumps(dict(queries=out,errors='inspect pairs and boundary separately',final_pairs=rows[-1].get('pairs')),ensure_ascii=False))
