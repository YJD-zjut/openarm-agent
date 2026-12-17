"""Privileged offline layout comparison, not a perception or safety result."""
import json
from pathlib import Path
import mujoco as mj
import numpy as np
m=mj.MjModel.from_xml_path('runs/6a10197a05864eab94f8dd0a4590f0c0/actual.xml')
names=['ketchup_1_main','bbq_sauce_1_main','basket_1_main']
addresses={n:int(m.jnt_qposadr[m.body_jntadr[m.body(n).id]]) for n in names}
root=Path('runs/cross14');base=np.load(root/'3302/states.npy',allow_pickle=False)[0];out={}
for p in sorted(root.glob('*/states.npy')):
 s=np.load(p,allow_pickle=False)[0];row={}
 for name,a in addresses.items():
  q=s[1+a:1+a+7];b=base[1+a:1+a+7]
  row[name]=dict(position_m=q[:3].tolist(),delta_xyz_m=(q[:3]-b[:3]).tolist(),quat_wxyz=q[3:].tolist())
 out[p.parent.name]=row
print(json.dumps(dict(addresses=addresses,layouts=out,scope='offline privileged; static file only'),indent=2))
