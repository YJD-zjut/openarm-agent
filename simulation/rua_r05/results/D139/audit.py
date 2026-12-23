"""Privileged offline pose intervention. mj_forward only; not a legal online input."""
import json,sys
from pathlib import Path
import numpy as np
import mujoco as mj
root=Path(sys.argv[1])
m=mj.MjModel.from_xml_path(str(root/'actual.xml'));d=mj.MjData(m)
rows=list(map(json.loads,(root/'evaluation/a11.jsonl').open()))
last=json.loads((root/'control/audit.jsonl').read_bytes().splitlines()[-1])
actual=next(r for r in rows if r['key'][0]==last['receipt']['execution'] and r['index']==last['receipt']['first']['sample'])
initial=next(r for r in rows if r['terminal'])
def setbody(b,obj):
 j=m.body_jntadr[b];assert j>=0 and m.jnt_type[j]==mj.mjtJoint.mjJNT_FREE
 q=m.jnt_qposadr[j];d.qpos[q:q+3]=obj['xyz'];d.qpos[q+3:q+7]=obj['quat']
for b in (19,21):setbody(b,actual['objects'][str(b)])
report=[]
for phase in ('actual','initial_yellow','actual_again'):
 if phase=='initial_yellow':setbody(19,initial['objects']['19'])
 elif phase=='actual_again':setbody(19,actual['objects']['19'])
 mj.mj_forward(m,d)
 pairs=[dict(geoms=list(map(int,c.geom)),distance_m=float(c.dist))
        for c in d.contact if {int(m.geom_bodyid[g]) for g in c.geom}=={19,21}]
 report.append(dict(phase=phase,pairs=pairs))
assert report[0]['pairs'] and not report[1]['pairs'] and report[0]['pairs']==report[2]['pairs']
assert d.time==0
print(json.dumps(dict(source_sample=actual['index'],source_time=actual['time'],
 yellow_actual=actual['objects']['19'],yellow_initial=initial['objects']['19'],
 blue_fixed=actual['objects']['21'],conditions=report,physics_steps=0,
 scope='Only free-body transforms fixed/replaced for pair collision. Robot and other objects not reconstructed; no valid whole-world or trajectory conclusion.'),indent=2))
