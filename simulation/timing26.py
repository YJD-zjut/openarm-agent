"""Post hoc privileged timing, independent of policy. Check object indexing against endpoint audit."""
from pathlib import Path
import numpy as np,json
from scipy.spatial.transform import Rotation
for i in range(3101,3107):
 scores=list(map(json.loads,Path(f'../../{i}.jsonl').read_text().splitlines()))
 for r in scores:
  if not r['key'].endswith('_45_low'):continue
  p=Path('runs')/json.loads(Path('runs/'+r['key']+'.json').read_text())['run']
  z=np.array([json.loads(v)['state'] for v in (p/'evaluation/trace.jsonl').read_text().splitlines()])
  q=Rotation.from_quat(np.roll(z[:,13:17],-1,axis=1))
  assert abs(np.degrees((q[-1]*q[9].inv()).magnitude())-r['rot'])<1e-5
  assert abs(1000*(z[-1,10]-z[9,10])-r['dx'])<1e-5
  axis=q.apply([0,0,1])
  tilt=np.degrees(np.arccos(np.clip(axis@axis[9],-1,1)))
  k=int(np.load(p/'4.npz')['steps'])+11
  end=int(np.load(p/'5.npz')['steps'])
  crossing=np.flatnonzero(tilt>15)+1
  print(r['key'],k,round(tilt[k-1],2),int(crossing[0]) if len(crossing) else '-',end,round(tilt[end-1],2),round(tilt[-1],2))
