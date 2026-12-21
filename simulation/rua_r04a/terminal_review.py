"""S104 independent reconstruction. Original scores remain untouched."""
from rua_r04a.panda_files import archive
from pathlib import Path
from collections import Counter
import json,sys,gzip
p=Path(sys.argv[1])
files,n,wire,data=archive(p)
events=list(map(json.loads,next(p.glob('????????????????????????????????.jsonl')).read_bytes().splitlines()))
get=lambda kind:[e for e in events if e['kind']==kind]
assert not events[-1]['unknown'] and not events[-1]['locked']
delivery={e['wire']:e for e in get('delivery') if e['accepted_response']}
received={}
tokens=0
for i in range(1,n+1):
    w=wire(i)
    d=delivery[files[f'{i}.wire']]
    tokens+=json.loads((p/f'{i}.response').read_bytes())['usage']['total_tokens']
    for m in w['messages']:
        if m.get('tool_call_id') in d['receipt_ids']:
            received.setdefault(m['tool_call_id'],(i,json.loads(m['content'])))
print('wire',n,tokens)
receipts={e['call_id']:e['result'] for e in get('receipt')}
intents={e['cid']:e for e in get('g2_intent')}
decisions={e['id']:e['intent'] for e in get('decision')}
for k,v in decisions.items():
    if v['name']!='workspace':continue
    cid=v['call_id']
    r=receipts[cid]
    turn,msg=received[cid]
    assert msg==r
    children=[c for c in get('component') if c['parent']==k]
    for c,item in zip(children,r.get('components',[]),strict=True):
        key=c['child']
        actual=intents[key]
        assert key==item['call_id'] and actual['parent']==cid and c['args']==actual['args']
        assert actual['tool']==item['tool']==c['tool'] and not item.get('execution')
        assert receipts[key]['status']==item['status'] and not receipts[key].get('execution')
    print('parent received',turn,r['status'],Counter(c['tool'] for c in children))
assert len(get('component'))==len([v for v in intents.values() if v['parent']])
ops={e['id']:decisions[e['decision']]['call_id'] for e in get('execution')}
assert set(ops)=={e['execution'] for e in get('dispatch')}
a=data('a11.jsonl')
b=data('boundary.jsonl')
pairs=data('pairs.jsonl')
assert gzip.decompress((p/'boundary.jsonl.gz').read_bytes())==(p/'control/audit.jsonl').read_bytes()
i=0
for row,pair in zip(a,pairs,strict=True):
    assert not row['error'] and abs(row['time']-.002*i)<1e-8
    assert [row[k] for k in ['key','index','terminal','time']]==pair[:4]
    if not row['terminal']:i+=1
assert i==sum(q['scans'] for q in b)==25*229
for q in b[1:]:
    cid=ops[q['receipt']['execution']]
    r=receipts[cid]
    assert not intents[cid]['parent'] and not q['errors'] and r['steps']==q['end']
    turn,msg=received[cid]
    body=msg.get('receipt',msg)
    assert {k:body[k] for k in r}==r
    print('delivered_extensions',sorted(body.keys()-r.keys()))
    if q['error']:assert q['error']=='endpoint_residual' and r['status']=='partial' and r['permission']=='new_check'
    print('direct',q['end'],r['status'],turn)
z0=next(r for r in a if r['terminal'])['objects']['19']['xyz'][2]
start=a[-1]['time']
for row in reversed(a):
    obj=row['objects']['19']
    fingers={g for g,bid,ok in row['fingers'] if ok and bid==19}
    if not (fingers&{14,15} and fingers&{16,17}) or obj['links'] or obj['clearance']<=0 or obj['xyz'][2]-z0<=.03:break
    start=row['time']
last=a[-1]['objects']['19']
print('terminal rise, clearance, duration above 30mm with positive gap and bilateral contacts',
      last['xyz'][2]-z0,last['clearance'],a[-1]['time']-start)
