"""Archived ground-truth masks used only after inference."""
import os,json,hashlib,sys
from pathlib import Path
from types import SimpleNamespace
from collections import Counter
import numpy as np
from rua_r04b.anchor import frame,compare
out=Path(os.environ['R04_OUTPUT'])
for letter in 'ABCD':
    p=Path(sys.argv[1])/(out.parent/('R04M-RA09'+letter)/'log').read_text().split()[1]
    rows=list(map(json.loads,(p/'stream.jsonl').read_bytes().splitlines()))
    token=rows[0]['reference']
    s=SimpleNamespace(run=p,stream_dir=p/'stream',subscriptions={token:SimpleNamespace(log=rows)})
    idx=next(x['revision'] for x in rows if x['camera']=='d415')
    origin,seed=frame(s,token,idx)
    links=list(map(json.loads,(p/'evaluation/links.jsonl').read_bytes().splitlines()))
    ledger=[];counts=Counter()
    for e,link in zip(rows,links,strict=True):
        item,obs=frame(s,token,e['revision'])
        pairs=[compare(seed,obs,px) for px in ([299,183],[517,245])]
        mask=p/'evaluation'/e['file']
        assert hashlib.sha256(mask.read_bytes()).hexdigest()==link['sha256'] and link['evidence']==e['evidence']
        with np.load(mask) as truth:
            for label,r in zip(('block1','block0'),pairs):
                for h in ('static','rigid_tcp'):
                    v=r[h]
                    if v['status']=='measured':
                        x,y=v['pixel']
                        v['offline_hit']=bool(truth[label][y,x])
                        counts[label,h,v['offline_hit']]+=1
                assert r['identity'] is None and r['load'] is None
        ledger.append(dict(revision=e['revision'],camera=e['camera'],t=e['time_s'],tests=pairs))
    mids=[r['tests'][0]['static']['rgb'] for r in ledger if r['camera']=='d415' and 1.5<=r['t']<4]
    print(letter,len(rows),np.median(mids,axis=0),dict(counts))
    (out/(letter+'.json')).write_text(json.dumps(ledger))
