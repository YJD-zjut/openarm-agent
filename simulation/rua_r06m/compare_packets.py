"""Offline reconciliation of failed PAIR1 composite assertion."""
from pathlib import Path
import os,json,hashlib
import numpy as np
out=Path(os.environ['R04_OUTPUT'])
j=out.parent/'M01-R06PAIR1'
a,b=[json.loads((j/(mode+'.json')).read_bytes()) for mode in ('serial','parallel')]
def packet(run,row):
    p=Path('runs')/run['run']/'stream'/row['file']
    assert 'sha256:'+hashlib.sha256(p.read_bytes()).hexdigest()==row['evidence']
    return np.load(p,allow_pickle=False)
rows=[]
for x,y in zip(a['rows'],b['rows'],strict=True):
    diff=[k for k in ('camera','sim_s','operation_count','rgb_sha256','positive_finite') if x[k]!=y[k]]
    with packet(a,x) as l,packet(b,y) as r:
        z=l['z']-r['z']
        delta=np.abs(l['rgb'].astype(int)-r['rgb'])
        rows.append(dict(rev=x['revision'],camera=x['camera'],sim_s=x['sim_s'],diff=diff,
            rgb_changed=int(np.any(delta,axis=2).sum()),rgb_max=int(delta.max()),
            depth_changed=int(np.count_nonzero(z)),depth_max_m=float(np.max(np.abs(z))),
            K_equal=np.array_equal(l['K'],r['K']),T_equal=np.array_equal(l['T'],r['T'])))
summary=dict(pairs=len(rows),rgb_pairs_changed=sum(r['rgb_changed']>0 for r in rows),
             depth_pairs_changed=sum(r['depth_changed']>0 for r in rows),
             peak_changed_pixels=max(r['rgb_changed'] for r in rows),
             max_channel_delta=max(r['rgb_max'] for r in rows),
             fields=sorted({f for row in rows for f in row['diff']}),
             all_KT_equal=all(r['K_equal'] and r['T_equal'] for r in rows))
print(summary)
(out/'delta.json').write_text(json.dumps(dict(summary=summary,rows=rows),indent=2))
