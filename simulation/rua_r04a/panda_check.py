"""R04S101, independent raw joins. Neither execute nor import peer code."""
import hashlib,json,gzip,sys,re,os
from pathlib import Path
from itertools import groupby
p=Path(sys.argv[1])
read=lambda n:json.loads((p/n).read_bytes())
sha=lambda b:hashlib.sha256(b).hexdigest()
files=read('files.json')
count=sum(f.endswith('.wire') for f in files)
def wire(i):
    def replace(m):return (p.parent/(m[1].decode()+'.b64')).read_bytes()
    raw=re.sub(rb'@R02PNG([0-9a-f]{64})@',replace,(p/f'{i}.wire.refs').read_bytes())
    assert sha(raw)==files[f'{i}.wire']
    assert sha((p/f'{i}.response').read_bytes())==files[f'{i}.response']
    return json.loads(raw)
def data(n):
    raw=gzip.decompress((p/(n+'.gz')).read_bytes())
    assert sha(raw)==files['evaluation/'+n]
    return list(map(json.loads,raw.splitlines()))
events=list(map(json.loads,next(p.glob('????????????????????????????????.jsonl')).read_bytes().splitlines()))
end=events[-1]
assert end['locked'] and end['unknown']
token=0
for i in range(1,count+1):
    w=wire(i)
    token+=read(f'{i}.response')['usage']['total_tokens']
print('wire',i,token)
dispatch=[r for r in events if r['kind']=='dispatch']
last=dispatch[-1]['execution']
ack,=[r for r in events if r['kind']=='unverified_ack' and r['execution']==last]
receipt,=[r for r in events if r['kind']=='receipt' and r['result'].get('execution')==last]
d,=[r for r in events if r['kind']=='delivery' and receipt['call_id'] in r['receipt_ids']]
turn,=[i for i in range(1,count+1) if files[f'{i}.wire']==d['wire']]
assert d['accepted_response'] and receipt['result']['status']=='unknown'
msg,=[m for m in wire(turn)['messages'] if m.get('tool_call_id')==receipt['call_id']]
assert json.loads(msg['content'])['receipt']==receipt['result'] and json.loads(msg['content'])['physical_stop']=='not established'
print('unknown',last,ack['verification_error'],turn,len(dispatch),end)
rows=data('a11.jsonl'); pairs=data('pairs.jsonl'); boundaries=data('boundary.jsonl')
steps=len((p/'evaluation/trace.jsonl').read_bytes().splitlines())
assert sha((p/'evaluation/trace.jsonl').read_bytes())==files['evaluation/trace.jsonl']
assert sum(b['scans'] for b in boundaries)==steps*25
print('steps',steps)
assert boundaries[-1]['receipt']['execution']==last
assert sha((p/'evaluation/loads.jsonl.gz').read_bytes())==files['evaluation/loads.jsonl.gz']
loads={round(r['solve_s'],6):r for r in map(json.loads,gzip.open(p/'evaluation/loads.jsonl.gz')) if str(r['target'])=='19'}
for r,a in zip(rows,pairs,strict=True):
    assert [r[k] for k in ['key','index','terminal','time']]==a[:4]
for k,g in groupby(rows,lambda r:r['key'][0]):
    seq=list(g)
    if k!=last and seq[0]['action']!='close':continue
    print(k,seq[0]['action'],len(seq),seq[0]['time'],seq[-1]['time'])
    by={}
    for r in seq:
        fingers={f for f,b,_ in r['fingers'] if b==19}
        l=loads.get(round(r['time'],6))
        roles=set(c['role'] for c in l['contacts']) if l and not r['terminal'] else set()
        for tag,ok in [('both',bool(fingers&{14,15} and fingers&{16,17})),('touch',bool(fingers)),('opposed',r['facts']['opposed_recent']),('table','table' in roles),('hand','hand' in roles)]:
            if ok:by.setdefault(tag,[]).append(r['time'])
        if k==last:
            print(r['index'],r['fingers'],round(r['time'],4),sorted(fingers),sorted(roles),r.get('error'),r['objects']['19']['xyz'][2])
    print({k:(len(v),v[0],v[-1]) for k,v in by.items()})
print('first',boundaries[-1]['receipt'])
