"""Retrospective projection across the held-object goal boundary. No new inference."""
from pathlib import Path
from hashlib import sha256
import base64
import io
import json
import numpy as np
from .patch_replay import OUT, OpenArmFeed, reference
from .b_surface import project,tcp

prior = OUT.parent/'I01-R06BVIEW1'
job = OUT.parent/'M05-R06BPLACE1'
root = job/'stage/simulation/runs'/(job/'run').read_text()
rows = json.loads((prior/'observed.json').read_bytes())
edges = [r for r in rows if 'fresh' in r]
initial, edge, last = edges
reply = json.loads((prior/'professional-service'/(edge['fresh']['request']+'.response.json')).read_bytes())
assert reply['client_request_id']==edge['fresh']['request']
assert reply['source']['snapshot_id']==edge['state']
with np.load(io.BytesIO(base64.b64decode(reply['probability_npz_base64'],validate=True))) as data:
    probability=data['probability']
assert sha256(probability.astype('<f4').tobytes()).hexdigest()==reply['probability_array_sha256']
def archived(view, queries):
    assert queries==[reply['description']]
    return [(probability,reply)]
reference_id=json.loads((root/'stream.jsonl').read_bytes().splitlines()[0])['reference']
feed=OpenArmFeed(root,reference_id,['d415','d435'],lambda *a,**k:None)
feed.poll()
feed.finish_publications()
_,origin=feed._verified(edge['revision'])
mask,_,regions=reference(origin,archived)
assert edge['fresh']['query']==regions.identity and edge['both']
points=origin.view.xyz[mask]
inverse=np.linalg.inv(tcp(origin))
following=[]
active=True
for r in rows:
    if r['revision']<=edge['revision']:continue
    e,obs=feed._verified(r['revision'])
    assert e['state_id']==r['state'] and e['time_s']==r['t']
    # Drop this conditional prediction at loss. Never attach on a later contact.
    active=active and r['both']
    now=None
    if active:
        T=tcp(obs)@inverse
        now=project(points@T[:3,:3].T+T[:3,3],obs)
    following.append(dict(revision=r['revision'],t=r['t'],continuous_bilateral=active,
                          original=r['appearance'],renewed=now,
                          appearance=bool(now['signed']>0) if now and now['sufficient'] else None,
                          physical_identity=None))
(OUT/'projection.json').write_text(json.dumps(following,indent=2,allow_nan=False))

# Compare independent physical logs only after freezing all observation results.
old=Path.home()/'evorua-r06-i03-fixed/simulation/runs/4b69ab9d76ba4cbb9b5672a0d606037c'
tab=Path.home()/'evorua-management/research/r06_monitor/E02/index.tsv'
index={k:h for h,_,k in (s.split('\t') for s in tab.read_text().splitlines())}
for k in ('physics.npz','contacts.json','window.json'):
    assert sha256((old/k).read_bytes()).hexdigest()==index[k]
with np.load(old/'physics.npz') as a,np.load(root/'physics.npz') as b:
    assert set(a.files)==set(b.files)
    same={k:np.array_equal(a[k],b[k]) for k in a.files}
    length=len(a['time'])
same.update({k:(old/k).read_bytes()==(root/k).read_bytes() for k in ('contacts.json','window.json')})
def count(records,key):
    return dict(known=sum(t[key] is not None for t in records),red=sum(t[key] is True for t in records),
                unknown=sum(t[key] is None for t in records))
held=[r for r in following if r['continuous_bilateral']]
after=[r for r in following if not r['continuous_bilateral']]
report=dict(run=root.name,reference=old.name,arrays_equal=same,samples=length,
            boundary=edge['revision'],seed_pixels=len(points),held=len(held),post_loss=len(after),
            original=count(held,'original'),renewed=count(held,'appearance'),after=count(after,'appearance'))
print(report)
(OUT/'result.json').write_text(json.dumps(report,indent=2))
