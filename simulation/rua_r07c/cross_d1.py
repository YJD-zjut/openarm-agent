"""Recompute D1 forward counts and four read equivalences from Monitor's raw service."""
import sys,json,tarfile,io,base64,hashlib
from pathlib import Path
import numpy as np
root=Path(sys.argv[1])
def sha(data):return hashlib.sha256(data).hexdigest()
for line in (root/'SHA256SUMS').read_text().splitlines():
    digest,name=line.split(maxsplit=1)
    assert sha((root/name).read_bytes())==digest
with tarfile.open(root/'raw.tar.xz') as t:
    records={p.name:json.load(t.extractfile(p)) for p in t if p.name.endswith('.json')}
all_ids=set()
for tag in ['demand','one_slot','split']:
    log=json.loads((root/f'{tag}.json').read_text())
    ids=set()
    for s in log['service']:
        k=s['request']
        assert k not in all_ids
        ids.add(k); all_ids.add(k)
        w,r=[records[f'service/{k}.{suffix}.json'] for suffix in ['wire','response']]
        assert k==w['client_request_id']==r['client_request_id']
        assert sha(base64.b64decode(w['image_base64']))==s['image']==r['image_sha256']==w['image_sha256']
        assert w['description']==r['description']==s['query']
        with np.load(io.BytesIO(base64.b64decode(r['probability_npz_base64'])),allow_pickle=False) as npz:
            assert len(npz.files)==1
            assert sha(npz[npz.files[0]].tobytes())==r['probability_array_sha256']==s['array']
    used=set()
    rows=[]
    for x in log['results']:
        k=x['request']
        used.add(k)
        assert k in ids
        r=records[f'service/{k}.response.json']
        assert x['array']==r['probability_array_sha256'] and x['image']==r['image_sha256']
        rows.append([x[key] for key in ('query','focus','revision','evidence','image','array','regions','peak')])
    if tag=='demand':baseline=(log['prefix'],rows)
    assert len(rows)==4 and baseline==(log['prefix'],rows)
    print(tag,len(ids),len(ids-used),len(rows))
assert len(all_ids)==sum(k.endswith('.response.json') for k in records)
