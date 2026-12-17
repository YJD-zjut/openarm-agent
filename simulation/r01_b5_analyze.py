"""Offline comparison of actual B5 observations against requested TCP line."""
import json
from pathlib import Path
import numpy as np
from r01_shadow import Static
from r01_b4_tracking import compare
root=Path('../../R01')
out={}
for group in 'AB':
 p=Path((root/('b5-attempt-'+group)).read_text().splitlines()[-1])
 rows=[json.loads(x) for x in (p/'evaluation/trace.jsonl').read_text().splitlines()]
 s=Static(p/'actual.xml')
 xyz=[]
 for r in rows[9:]:
  state=np.array(r['state']);s.reset(state[1:1+s.m.nq]);xyz.append(s.fk(state[1:8])[0].tolist())
 start=np.array(xyz[0]);target=start+np.array([0,-.1,0])
 metrics=compare([start,target],xyz)
 out[group]=dict(steps=len(rows),tracked_samples=len(xyz),max_cross_track_mm=metrics['max_cross_track']*1000,end_error_mm=metrics['end_error']*1000,backtrack_mm=metrics['backtrack']*1000,reference='straight TCP between reset and requested target',scope='diagnostic; does not prove continuous clearance or grasp')
print(json.dumps(out,indent=2))
