"""Independent idle counterfactual for the cylinder next to the E03 cube."""
from pathlib import Path
import json,os
import numpy as np
from rua_r04b.diverse import Diverse
j=Path(os.environ['R04_OUTPUT'])
p=Path((j.parent/'R04M-RB43C/log').read_text().splitlines()[-1])
prior=np.load(p/'physics.npz')
study=Diverse('E03')
cfg=study.setup()[0]
assert cfg==json.loads((p/'config.json').read_bytes())
s=study.sim_class(cfg)
print('idle',s.run.name,flush=True)
study.started(s)
try:
    s.step(round((prior['time'][-1]-s.d.time)/s.m.opt.timestep))
    assert not s.ops
finally:
    s.close()
test=np.load(s.run/'physics.npz')
assert np.array_equal(prior['time'],test['time'])
assert np.array_equal(prior['qpos'][:45],test['qpos'][:45])
i=s.layout['block0']
def pos(a):return a['qpos'][:,i:i+3]
print('idle max mm',1000*np.max(np.linalg.norm(pos(test)-pos(test)[40],axis=1)))
print('between trajectories max mm',1000*np.max(np.linalg.norm(pos(test)-pos(prior),axis=1)))
print('idle contacts',set(x for pairs in json.loads((s.run/'contacts.json').read_bytes()) for pair in pairs if 'block0' in pair for x in pair))
