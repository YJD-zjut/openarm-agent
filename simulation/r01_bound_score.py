"""Offline, never loaded in the protected worker."""
import json
from pathlib import Path
from r01_lift_score import audit
root=Path('../../R01/bound/release')
def lines(p):return list(map(json.loads,p.read_text().splitlines()))
total=scans=tails=0
for p in sorted(root.glob('*.json')):
    if not p.stat().st_size:continue
    a=json.loads(p.read_text())
    key=a['key']
    folder=Path('runs')/a['run']
    src=folder/'evaluation'
    rows=lines(src/'boundary.jsonl')
    trace=lines(src/'trace.jsonl')
    ledger=lines(next(x for x in folder.glob('*.jsonl') if x.name!='context.jsonl'))
    assert [r['receipt']['execution'] for r in rows[1:]]==[r['execution'] for r in ledger if r['kind']=='dispatch']
    assert len(trace)==a['steps']==rows[-1]['end']
    last=0
    for r in rows:
        assert not r['errors'] and r['start']==last
        assert r['scans']==(r['end']-last)*25
        last=r['end']
        scans+=r['scans'];tails+=1
    total+=last
    if key=='jaw':
        print(key,last,[r['body']['gap_m'] for _,r in a['results']])
        continue
    old=json.loads((Path('../../R01/lift08/release')/(key+'.json')).read_text())
    prior=lines(Path('runs')/old['run']/'evaluation/trace.jsonl')
    eq=all(t['state']==u['state'] and t['u']==u['u'] for t,u in zip(trace,prior))
    print('max state, command deltas',*[max(abs(i-j) for t,u in zip(trace,prior) for i,j in zip(t[k],u[k])) for k in ('state','u')])
    first=rows[-1]['receipt']['first']
    if p.stem=='release':
        b=audit(dict(key=old['key'],run=a['run'],steps=last,stop='open'))
        (root/'release.score').write_text(json.dumps(b))
        print('release final pairs', [x for x in b['frames'][-1]['contacts'] if 'gripper' in str(x)])
        print('supported open',last,first,[r['body']['gap_m'] for _,r in a['results']])
        continue
    complete=len(a['results'])==5 and all(r['status']=='motion_completed' for _,r in a['results'])
    d=dict(key=old['key'],run=a['run'],steps=last,stop='complete' if complete else 'interrupted',
           after=rows[-1]['start'])
    result=audit(d,trace)
    score=result['scores'][old['target']]
    (root/(p.stem+'.score')).write_text(json.dumps(result))
    print(p.stem,key,last,'matched',min(len(prior),last),eq,score['valid'],round(score['last']['lift_mm'],3),first,flush=True)
print('steps scans terminal',total,scans,tails)
