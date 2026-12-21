"""Post hoc only. No labels are imported by the policy or the region tool."""
from collections import Counter
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace
import os

import numpy as np
from rua_r04a.region_history import measure

root=Path(os.environ['OPENARM_SIM_ROOT'])/'R04M-jobs'
out=Path(os.environ['R04_OUTPUT'])
read=lambda f:list(map(json.loads,f.read_bytes().splitlines()))
base=Path('runs/3bd018bdec7144aa905f76dd3852f30b')
for tag in 'ABCD':
    job=root/('R04M-RA09'+tag)
    assert (job/'exit').read_text().strip().endswith(' 0')
    p=Path('runs')/(job/'log').read_text().splitlines()[0].split()[1]
    rows=read(p/'stream.jsonl')
    ref=rows[0]['reference']
    proxy=SimpleNamespace(run=p,stream_dir=p/'stream',subscriptions={ref:SimpleNamespace(log=rows)})
    box=[289,173,309,193]
    data=measure(proxy,ref,'d415',box)
    sample={r['revision']:r for r in data['samples']}
    with np.load(base/'physics.npz') as a,np.load(p/'physics.npz') as b:
        same={k:np.array_equal(a[k],b[k]) for k in a.files}
    counts=Counter()
    for e,link in zip(rows,read(p/'evaluation/links.jsonl'),strict=True):
        f=e['file']
        assert e['evidence']==link['evidence'] and f==link['file'] and link['state']==e['state_id']
        path=p/'evaluation'/f
        assert hashlib.sha256(path.read_bytes()).hexdigest()==link['sha256']
        assert 'sha256:'+hashlib.sha256((p/'stream'/f).read_bytes()).hexdigest()==e['evidence']
        with np.load(path) as masks:
            roi=masks['block1'][173:193,289:309]
            if e['camera']=='d415':
                r=sample[e['revision']]
                r.update(blue_object_pixels=int(roi.sum()),box_pixels=int(masks['block0'][173:193,289:309].sum()))
            counts[e['camera'],e['status']]+=1
    events=read(p/'fixture.jsonl')
    start,end=[x['time_s'] for x in events]
    mids=[v for v in sample.values() if start<=v['t']<end]
    print(tag,p.name,same,counts,len(mids),Counter(tuple(v['rgb_median']) for v in mids),
          'visible',min(v['blue_object_pixels'] for v in mids),max(v['blue_object_pixels'] for v in mids))
    (out/(tag+'.json')).write_text(json.dumps(dict(run=p.name,match=same,events=events,roi=data),indent=2))
