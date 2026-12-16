"""Read-only audit. Run in simulation after score43e."""
from pathlib import Path as P
import json,hashlib,numpy as np
from PIL import Image
from collections import Counter
def rows(p):return list(map(json.loads,p.read_text().splitlines()))
def read(p):return json.loads(p.read_bytes())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
out=P('../../e43/release')
for x in rows(out/'effects.jsonl'):
 d=P('runs')/x['run']
 a=[v['result'] for v in read(d/'events.json')['calls'] if 'preview' in v['result']]
 masks=[np.asarray(Image.open(d/(v['id']+'.png')))>0 for v in a]
 if x['case'].endswith(('abort','fresh','fixed','refresh')):
    u,v=(np.load(d/f'{i}.npz') for i in [1,2])
    assert set(u)==set(v) and all(np.array_equal(u[k],v[k]) for k in u)
 print(x['case'],[int(m.sum()) for m in masks],int(np.count_nonzero(masks[0]^masks[1])) if len(a)>1 else None)
for i in range(41,45):
 for b in 'KB':
    k=b+str(i);d=P('runs')/read(P('runs/YA18f')/k/'run.json')['run']
    e=read(d/'events.json');w=[read(d/(j['wire']+'.wire')) for j in rows(d/'context.jsonl')]
    tools={t['function']['name']:list(t['function']['parameters']['properties']) for t in w[0]['tools']}
    assert all(j['tools']==w[0]['tools'] for j in w)
    if k=='K41':first=tools;print(first)
    assert first==tools
    print(k,d.name,len(w),e['termination'],[(v['result']['status'],v['result']['reason'],any(m.get('tool_call_id')==v['id'] for j in w[v['i']+1:] for m in j['messages'])) for v in e['calls'] if v['tool'] in ('execute_grasp_attempt','place_on_support')])
r=rows(P('../../audit43/release/inventory.jsonl'))
seen=set();counts=Counter()
with (out/'history.jsonl').open('w') as f:
 for x in r:
    if not x.get('events_sha') or x['events_sha'] in seen:continue
    p=P('../../..')/x['path']/'events.json'
    if not p.is_file() or sha(p)!=x['events_sha']:continue
    seen.add(sha(p));e=read(p)
    for v in e.get('calls',[]):
        z=v.get('result') or {}
        if not isinstance(z,dict) or z.get('status') not in ('interrupted','not_started') or v.get('tool') not in ('execute_grasp_attempt','place_on_support'):continue
        i=v.get('i');n=len(e.get('requests',[]))
        more=n>i+1 if isinstance(i,int) and n>i else None
        counts[z['status'],more,e.get('termination')=='safety_stop']+=1
        print(json.dumps([x['events_sha'],x['run'],i,n,v['tool'],z['status'],z.get('reason'),e.get('termination'),more]),file=f)
print(len(r),len(seen),counts)
