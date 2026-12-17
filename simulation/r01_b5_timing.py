"""Compare recorded end observations to forward kinematics; no integration."""
import json
from pathlib import Path
from unittest.mock import patch
import mujoco as mj
import numpy as np
from r01_shadow import Static
root=Path('../../R01')
out={}
with patch.object(mj,'mj_step',side_effect=AssertionError('integration prohibited')):
 for group,index in [('A',2),('B',3)]:
  p=Path((root/('b5-attempt-'+group)).read_text().splitlines()[-1]);s=Static(p/'actual.xml')
  trace=[json.loads(x) for x in (p/'evaluation/trace.jsonl').read_text().splitlines()]
  packet=np.load(p/(str(index)+'.npz'),allow_pickle=False)
  values=[]
  for record in trace[-2:]:
   state=record['state'];s.reset(np.asarray(state[1:1+s.m.nq]));pos,_=s.fk(np.asarray(state[1:8]))
   values.append(dict(step=record['step'],time=state[0],delta_mm=((pos-packet['eef'])*1000).tolist()))
  assert trace[-1]['step']==int(packet['steps']) and abs(trace[-1]['state'][0]-float(packet['time']))<1e-10
  out[group]=dict(packet_step=int(packet['steps']),packet_time=float(packet['time']),qpos_fk_minus_observation=values)
print(json.dumps(out,indent=2))
