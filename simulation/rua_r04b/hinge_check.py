import os,json,hashlib,sys
from pathlib import Path
from types import SimpleNamespace
from collections import Counter
import numpy as np
from rua_r04b.hinge import DelayedAnchor
from rua_r04b.decision import Policy
from rua_r04b.anchor import frame
class Candidate(DelayedAnchor,Policy):pass
exp=Candidate('change')
_,tools,_,_=exp.setup()
out=Path(os.environ['R04_OUTPUT'])
for letter in 'ABCD':
    p=Path(sys.argv[1])/(out.parent/('R04M-RA09'+letter)/'log').read_text().split()[1]
    rows=list(map(json.loads,(p/'stream.jsonl').read_bytes().splitlines()))
    token=rows[0]['reference']
    s=SimpleNamespace(run=p,stream_dir=p/'stream',subscriptions={token:SimpleNamespace(log=rows)},ops=[])
    def both(e):return e['contacts']==dict(left=True,right=True)
    pivot=next(e for e in rows if both(e))
    group=[e for e in rows if e['time_s']>=pivot['time_s']]
    loss=next((e['time_s'] for e in group if not both(e)),None)
    ledger=[];counts=Counter()
    name='compare_motion_interval'
    for label,pixel in [('block0',[517,245]),('block1',[299,183])]:
        a=dict(reference=token,seed_revision=1,pixel=pixel,anchor_revision=pivot['revision'],
               revisions=[e['revision'] for e in group])
        exp.validate_arguments(s,name,a,exp.tools_for(s,tools))
        assert exp.call(s,name,dict(a,revisions=[1]),{})['error']=='invalid_time_order'
        r=exp.call(s,name,a,{})
        assert r['executed'] is False and not r['action_snapshot']
        links=list(map(json.loads,(p/'evaluation/links.jsonl').read_bytes().splitlines()))
        for e,row in zip(group,r['rows'],strict=True):
            link=links[e['revision']-1]
            mask=p/'evaluation'/e['file']
            assert hashlib.sha256(mask.read_bytes()).hexdigest()==link['sha256'] and link['evidence']==e['evidence']
            phase='after_gap' if loss is not None and e['time_s']>=loss else 'paired'
            with np.load(mask) as truth:
                for h in ('static','after_anchor'):
                    v=row[h]
                    status=v['status']
                    if status=='measured':
                        x,y=v['pixel']
                        status='hit' if truth[label][y,x] else 'miss'
                    counts[label,phase,h,status]+=1
                    v['offline']=status
            assert row['identity'] is None and row['load'] is None
        ledger.append(r)
    print(letter,pivot['time_s'],loss,len(group),dict(counts))
    (out/(letter+'.json')).write_text(json.dumps(ledger))
