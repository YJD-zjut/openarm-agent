"""Offline clock bounds. No extrapolation through rendering or control."""
import json, os, hashlib
from pathlib import Path
import numpy as np

out=Path(os.environ['R04_OUTPUT'])
src=out.parent/'M05-R06LIVE2'
read=lambda p:json.loads(p.read_bytes())
timeline=read(src/'timeline.json')
root=Path('runs')/timeline['run']
reply=read(src/'review/result.json')
selection=read(src/'review/selection.json')
assert reply['status']=='available' and reply['request_id']==timeline['request_id']
rows=[json.loads(x) for x in (root/'stream.jsonl').read_text().splitlines()]
assert all(x['run']==root.name and x['clock']=='local_monotonic' for x in rows)
assert all(a['captured_ns']<b['captured_ns'] and a['time_s']<=b['time_s'] for a,b in zip(rows,rows[1:]))
for x in selection['rows']:
    event,=[y for y in rows if y['revision']==x['revision'] and y['reference']==x['reference']]
    assert event['captured_ns']==x['capture_ns'] and event['time_s']==x['sim_s']
    assert event['evidence']==x['evidence']=='sha256:'+hashlib.sha256((root/'stream'/x['file']).read_bytes()).hexdigest()
t0=selection['rows'][0]['sim_s']
ready=reply['ready_ns']
before=max(x['time_s'] for x in rows if x['captured_ns']<=ready)
after=min(x['time_s'] for x in rows if x['captured_ns']>ready)
stages=read(root/'stages.json')
contacts=read(root/'contacts.json')
with np.load(root/'physics.npz',allow_pickle=False) as f:
    t=f['time']
    assert len(t)==len(contacts) and np.all(np.diff(t)>0)
    q=f['qpos'][:,9:16]
def pairs(i):
    return sorted(set(tuple(sorted(p)) for p in contacts[i] if 'block0' in p and 'front_table' not in p))
hits=[i for i in range(len(t)) if pairs(i)]
i=hits[0] if hits else None
ix=lambda x:int(np.argmin(abs(t-x)))
a,b=ix(before),ix(after)
result=dict(run=root.name,request=reply['request_id'],input_sim_s=t0,reply_sim_bounds=[before,after],
    age_sim_bounds=[before-t0,after-t0],wall_age_s=[(ready-r['capture_ns'])/1e9 for r in selection['rows']],
    arm_joint_delta_norm_at_bracket_rad=[float(np.linalg.norm(q[k]-q[ix(t0)])) for k in (a,b)],
    phase=[s['label'] for s in stages if s['initial_time']<=after and s['finished_time']>=before],
    first_sampled_non_table_block_contact=None if i is None else [float(t[i]),pairs(i)],
    block_non_table_pairs_at_input=pairs(ix(t0)),
    bracket_non_table_contact_samples=sum(bool(pairs(k)) for k in range(a,b+1)),
    bracket_samples=b-a+1,scope='Recorded samples only; no inference about unsampled contacts, directions or use by controller.')
print(result)
(out/'age.json').write_text(json.dumps(result,indent=2))
(out/'SHA256SUMS').write_text(''.join(hashlib.sha256(x.read_bytes()).hexdigest()+'  '+x.name+'\n' for x in [root/y for y in ['stream.jsonl','physics.npz','stages.json','contacts.json']]))
