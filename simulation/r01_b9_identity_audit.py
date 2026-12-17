"""Privileged post-hoc visual ray audit. Never passed to agent."""
import json
from pathlib import Path
from unittest.mock import patch
import mujoco as mj
import numpy as np
p=Path('runs/5ea0ab19634d4fcf8cc45fe383fcaa34')
m=mj.MjModel.from_xml_path(str(p/'actual.xml'));d=mj.MjData(m)
r=json.loads((p/'evaluation/trace.jsonl').read_text().splitlines()[9])['state']
d.qpos[:]=r[1:1+m.nq]
packet=np.load(p/'1.npz',allow_pickle=False)
response=json.load(open(p/'1.response'))['choices'][0]['message']['tool_calls']
out=[]
with patch.object(mj,'mj_step',side_effect=AssertionError('no integration')):
 mj.mj_fwdPosition(m,d)
 for call in response:
  q=json.loads(call['function']['arguments']);x,y=q['x'],q['y'];k=packet['agentview_K'];t=packet['agentview_T'];depth=packet['agentview_z'][y,x]
  ids=np.empty(1,np.int32);v=t[:3,:3]@np.linalg.solve(k,np.array([x,y,1.]));dist=mj.mj_ray(m,d,t[:3,3].copy(),v,np.array([0,1,1,1,1,1],np.uint8),1,-1,ids)
  i=int(ids[0]);name=m.body(m.geom_bodyid[i]).name if i>=0 else None
  out.append(dict(pixel=[x,y],body=name,geom=i,ray_axial_depth_m=float(dist),observed_depth_m=float(depth),depth_difference_mm=float(abs(dist-depth)*1000),privileged=True))
print(json.dumps(out,indent=2))
