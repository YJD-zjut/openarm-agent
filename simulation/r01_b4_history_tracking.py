"""Compare historical OSC state records against post-hoc oracle plans only."""
import json
from pathlib import Path
import numpy as np
from r01_shadow import archived
from r01_b2 import paths_of
from r01_b4_tracking import compare
root=Path('../../R01')
p,_,states=archived(root,'K1')
row=json.loads((root/'b1/shadow.json').read_text())['K1-10-32']
paths=paths_of(row)
# 10th reset terminal through actual 32nd protection stop; no interpolation or rollout.
observed=states[9:32,1:8]
assert len(observed)==23
out={}
for key in ('direct0','direct2','rrt','[0.0, 0.0, 0.08]'):
    result=compare(paths[key],observed)
    result['actual_samples']=len(observed)
    result['actual_terminal_reached']=False
    result['same_planner_dispatched']=False
    out[key]=result
assert np.allclose(observed[0],paths['direct0'][0])
assert out['direct0']['end_error']>0
print(json.dumps(out,sort_keys=True))
