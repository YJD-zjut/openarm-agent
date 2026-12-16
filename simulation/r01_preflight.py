"""Read-only 3302 fixture inventory and sampled collision geometry."""
from pathlib import Path
import json
import sys
import numpy as np
import mujoco as mj
from unittest.mock import patch
from r01_shadow_audit import Compiled, MjSim, OffScreenRenderEnv
from r01_fixture_inventory import sha
from xml.etree import ElementTree as ET

out = Path(sys.argv[1])
fixture = Path('runs/cross14/3302')
run = Path('runs/d303d375d3a74277bc4341fb8ad7438a')
with patch.object(MjSim,'from_xml_string',side_effect=Compiled) as factory:
    try:
        OffScreenRenderEnv(bddl_file_name=str((fixture/'task.bddl').resolve()),
                           camera_heights=384,camera_widths=384,camera_depths=True)
    except Compiled:
        xml=factory.call_args.args[0]
(out/'compiled-input.xml').write_text(xml)
m=mj.MjModel.from_xml_string(xml)
d=mj.MjData(m)
files=[fixture/k for k in ('task.bddl','states.npy','source.json','cameras.json')]
files.extend([run/'config.json',run/'evaluation/trace.jsonl',run/'evaluation/boundary.jsonl'])
files.extend(Path(n.attrib['file']) for n in ET.fromstring(xml).iter() if 'file' in n.attrib)
(out/'inputs.json').write_text(json.dumps({str(p):sha(p.read_bytes()) for p in files},indent=2))
rows=list(map(json.loads,(run/'evaluation/boundary.jsonl').read_text().splitlines()))
(out/'command.json').write_text(json.dumps(rows[1]['cmd']))
robot={m.body('robot0_base').id}
for i in range(m.nbody):
    if m.body_parentid[i] in robot:
        robot.add(i)
def part(g):
    name=m.body(m.geom_bodyid[g]).name
    if name.startswith('gripper0'):
        return 'palm' if name=='gripper0_right_gripper' else 'finger'
    return 'arm'
geoms=[i for i in range(m.ngeom) if m.geom_contype[i] or m.geom_conaffinity[i]]
pairs=[]
for i in geoms:
    if m.geom_bodyid[i] not in robot:
        continue
    for j in geoms:
        if m.geom_bodyid[j] in robot:
            continue
        if (m.geom_contype[i]&m.geom_conaffinity[j]) or (m.geom_contype[j]&m.geom_conaffinity[i]):
            pairs.append((i,j))
states=[np.load(fixture/'states.npy')[0]]+[json.loads(l)['state'] for l in (run/'evaluation/trace.jsonl').read_text().splitlines()[:55]]
print('pairs',len(pairs),'dimensions',m.nq,m.nv,'base',m.body('robot0_base').pos)
minima={}
with (out/'geometry.jsonl').open('w') as log:
    for step,x in enumerate(states):
        assert len(x)==1+m.nq+m.nv
        d.qpos[:]=x[1:1+m.nq]
        d.qvel[:]=x[1+m.nq:]
        mj.mj_forward(m,d)
        closest={}
        for i,j in pairs:
            dist=mj.mj_geomDistance(m,d,i,j,2.,None)
            name=m.body(m.geom_bodyid[j]).name
            key=part(i)+'/'+('support' if name=='floor' else 'other')
            if m.body_weldid[m.geom_bodyid[i]]==m.body_weldid[m.geom_bodyid[j]]:key='fixed_mount'
            item=(dist,step,i,j,name)
            closest[key]=min(item,closest.get(key,item))
            minima[key]=min(item,minima.get(key,item))
        palm=d.body('gripper0_right_gripper')
        entry=dict(step=step,closest=closest,jaw=d.qpos[7:9].tolist(),palm=palm.xpos.tolist(),
                   rotation=palm.xquat.tolist(),base=d.body('robot0_base').xpos.tolist())
        print(json.dumps(entry),file=log)
        if step in (10,55):print(step,entry['jaw'],entry['palm'],entry['rotation'])
print(minima)
