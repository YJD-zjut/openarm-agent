"""Offline geometric surrogate only. No integration or actuator commands."""
import json
from pathlib import Path
import mujoco as mj
import numpy as np

root=Path('../../R01')
m=mj.MjModel.from_xml_path(str(root/'first/compiled-input.xml'))
d=mj.MjData(m)
def end(run):
    path=Path('runs')/run/'evaluation/trace.jsonl'
    return np.array(json.loads(path.read_text().splitlines()[-1])['state'][1:1+m.nq])
a=end('b0295acfd0144188920637d9db2df539')
b=end('5627a8dca80e4249b0f0f1873cca9b61')
robot={m.body('robot0_base').id}
for i in range(m.nbody):
    if m.body_parentid[i] in robot:
        robot.add(i)
pairs=[]
for i,body in enumerate(m.geom_bodyid):
    if body not in robot or m.body_weldid[body]==0:
        continue
    for j,other in enumerate(m.geom_bodyid):
        if other in robot:
            continue
        if (m.geom_contype[i]&m.geom_conaffinity[j]) or (m.geom_contype[j]&m.geom_conaffinity[i]):
            pairs.append((i,j))
minimum={}
for n,t in enumerate(np.linspace(0,1,101)):
    d.qpos[:]=a
    d.qpos[:9]=(1-t)*a[:9]+t*b[:9]
    mj.mj_forward(m,d)
    for i,j in pairs:
        name=m.body(m.geom_bodyid[i]).name
        part='finger' if 'finger' in name else 'palm' if 'gripper' in name else 'arm'
        entry=(mj.mj_geomDistance(m,d,i,j,2.,None),n,i,j)
        minimum[part]=min(entry,minimum.get(part,entry))
print('qpos interpolation from A to B, scene held at A',len(pairs),minimum)
