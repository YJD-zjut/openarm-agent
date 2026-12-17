"""Review-only A/B manifest. Never executes motion."""
import hashlib,json
from pathlib import Path
import numpy as np
from r01_b4_archive import audit
from r01_api import resolve
from r01_a11_guard import budget
p=Path('runs/5d23b1bb43304f099659721741968c2f')
e=next(json.loads(x) for x in (p/'69aeca7ecf7c49219fa915a7ef094ffd.jsonl').read_text().splitlines() if json.loads(x).get('kind')=='sample')
with np.load(p/'1.npz',allow_pickle=False) as data:
    scene=audit(e,data); xyz=data['eef'].tolist()
s=e['state']
steps=[dict(frame='world',xyz_m=[xyz[0],xyz[1]-.05,xyz[2]],yaw_world_rad=0.),dict(frame='world',xyz_m=[xyz[0],xyz[1]-.10,xyz[2]],yaw_world_rad=0.)]
a=resolve(steps[1],s); b0=resolve(steps[0],s)
b1=resolve(steps[1],dict(s,id='synthetic-post-motion',eef=b0['xyz']))
for i,cmd in enumerate((b0,b1)):budget(375,10+54*i,{k:cmd[k] for k in ('xyz','quat')})
assert a['xyz']==b1['xyz'] and a['quat']==b1['quat'] and 2*10+3*54==182
m=dict(status='review_only',execution_authorized=False,initial=dict(archive='K1',state_id=s['id'],snapshot_id=scene['id'],observation_hashes=scene['hashes'],eef=xyz),A=[a],B=[b0,b1],budget_control_steps=182,includes_resets=20,model_requests=0,notes=['synthetic post-motion state is not evidence','recheck physical state, protection and authorization at run time','no grasp, no retry'])
m['sha256']=hashlib.sha256(json.dumps(m,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()
print(json.dumps(m,sort_keys=True))
