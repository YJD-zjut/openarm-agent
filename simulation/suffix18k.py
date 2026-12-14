"""Compare cost only after the archived placement; no free simulated prefix claims."""
import json,hashlib
from pathlib import Path
def read(p):return json.loads(p.read_text())
r=Path('../g18/simulation/runs')
for a in map(json.loads,open('live.jsonl')):
 assert a['prefix_max']==0 and a['forced']==5 and a['attempts']<=14 and a['steps']<=230
 for label,h in [('before',a['q']['run']),('after',a['run'])]:
    p=r/h;ev=read(p/'events.json');calls=ev['calls'];hist=read(p/'history.json')
    req=ev['requests'][5:];roles=hist[-1]['role']
    act=[x['tool'] for x in calls if x['i']>=5]
    final=hist[-1].get('content') if roles=='assistant' else None
    print(a['key'],a['group'],label,a['official'],len(req),sum(x['usage']['total_tokens'] for x in req),round(sum(x['s'] for x in req),1),act,ev['termination'],str(final)[-160:])
    if label=='after':
        src=r/a['q']['run']
        def trace(z):return list(map(json.loads,(z/'evaluation/trace.jsonl').read_text().splitlines()))
        n=a['q']['step']
        assert all(x['u']==y['u'] and x['state']==y['state'] for x,y in zip(trace(src)[:n],trace(p)[:n],strict=True))
        assert 'current_geometry' in calls[4]['result']
