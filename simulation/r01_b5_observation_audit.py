"""Estimate observation age from archived end state. No physics step."""
import json
from pathlib import Path
from unittest.mock import patch
import mujoco as mj
import numpy as np
from r01_shadow import Static
root=Path('../../R01');out={}
with patch.object(mj,'mj_step',side_effect=AssertionError('integration forbidden')):
 for group,index in [('A',2),('B',3)]:
  p=Path((root/('b5-attempt-'+group)).read_text().splitlines()[-1]);s=Static(p/'actual.xml')
  record=json.loads((p/'evaluation/trace.jsonl').read_text().splitlines()[-1]);v=np.array(record['state']);n=s.m.nq
  q=v[1:1+n];vel=v[1+n:1+n+s.m.nv]
  packet=np.load(p/(str(index)+'.npz'),allow_pickle=False)
  assert int(packet['steps'])==record['step'] and abs(float(packet['time'])-v[0])<1e-10
  def estimate(dt):
   z=q.copy();z[:7]-=dt*vel[:7];s.reset(z);x,_=s.fk(z[:7]);return float(np.linalg.norm(x-packet['eef'])*1000)
  out[group]=dict(fresh_fk_mm=estimate(0.),reverse_euler_2ms_mm=estimate(.002),method='approximation, not a timestamp measurement')
print(json.dumps(out,indent=2))
