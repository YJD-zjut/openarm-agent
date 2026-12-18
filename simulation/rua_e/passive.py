"""Counterfactual comparison, independent scene, no commands or policy."""
import json
from pathlib import Path
import numpy as np
from general09 import Body
from rua_e.tasks import task
from backend import put

cfg=task('E03','place')[0]
root=Path(__file__).resolve().parents[1]/'runs'
trials=[root/'fc1dddc9786b46288c5586047bf7b107',root/'8ce02592904a4731a016974ba05813a2',
        root/'c3c575db67404be9915c86fa4dca0c03']
sim=Body(cfg)
print(sim.run.name,flush=True)
try:
    policy=sim.d.ctrl.copy()
    end=max(np.load(p/'physics.npz')['time'][-1] for p in trials)
    sim.step(round((end-sim.d.time)/sim.m.opt.timestep))
    assert np.array_equal(policy,sim.d.ctrl)
finally:
    sim.close()
z=np.load(sim.run/'physics.npz')
def position(p):
    j=json.loads((p/'layout.json').read_text())['block0']
    return np.load(p/'physics.npz')['qpos'][:,j:j+3]
ref=position(sim.run)
rows={}
for p in trials:
    a=position(p)
    b=ref[:len(a)]
    assert np.array_equal(np.load(p/'physics.npz')['time'],z['time'][:len(a)])
    other=[pair for pairs in json.loads((p/'contacts.json').read_text()) for pair in pairs
           if 'block0' in pair and 'front_table' not in pair]
    excursion=lambda x:float(np.linalg.norm(x-x[40],axis=1).max()*1000)
    rows[p.name]=dict(samples=len(a),measured_mm=excursion(a),passive_mm=excursion(b),
        max_difference_mm=float(np.linalg.norm(a-b,axis=1).max()*1000),sampled_other_contacts=len(other))
put(sim.run/'comparison.json',rows)
print(rows)
