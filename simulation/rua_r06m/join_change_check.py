"""Physical validation of the synthetic follow-up. No new integration."""
from pathlib import Path
from hashlib import sha256
import os,json
import numpy as np
from plan import PADS

out=Path(os.environ['R04_OUTPUT'])
job=out.parent/'M05-R06JOINCHANGE2'
run=Path('runs')/(job/'run').read_text()
r=json.loads((job/'comparison.json').read_bytes())
c=r['comparison']
assert c['run']==run.name and c['same_object'] is None and c['load_transfer'] is None
last=json.loads((run/'8.request.json').read_bytes())
assert any(m['role']=='tool' and json.loads(m['content'])==r for m in last['messages'])
addr=json.loads((run/'layout.json').read_bytes())['block0']
pairs=json.loads((run/'contacts.json').read_bytes())
with np.load(run/'physics.npz') as f:
    t=f['time']
    xyz=f['qpos'][:,addr:addr+3]
assert len(pairs)==len(t) and np.all(np.diff(t)>0)
def index(side):
    i=np.flatnonzero(t<=c[side]['source']['time_s'])[-1]
    return int(i)
a,b=index('first'),index('second')
def contacts(i):
    return {item for pair in pairs[i] if 'block0' in pair for item in pair}-{'block0'}
assert 'front_table' in contacts(a) and contacts(b)==set(PADS)
k=b
while k>a and contacts(k-1)==set(PADS):k-=1
delta=xyz[b]-xyz[a]
summary=dict(run=run.name,samples=[a,b],start=sorted(contacts(a)),end=sorted(contacts(b)),
    final_bilateral_only_span_s=t[b]-t[k],capture_minus_sample_ms=[1000*(c[key]['source']['time_s']-t[i]) for key,i in [('first',a),('second',b)]],
    observed_times_s=[t[a],t[b]],sampled_delta_mm=(1000*delta).tolist(),
    visual_vs_prior_sample_mm=float(np.linalg.norm(c['surface_delta_base_m']-delta)*1000),
    whole_interval_rigid_attached_contradicted_at_start=True,
    end_sampled_contact_only=True,policy_model_calls=0)
print(summary)
(out/'result.json').write_text(json.dumps(summary,indent=2))
(out/'manifest.sha256').write_text(''.join(sha256(p.read_bytes()).hexdigest()+'  '+str(p.relative_to(run))+'\n'
    for p in sorted(run.rglob('*')) if p.is_file()))
