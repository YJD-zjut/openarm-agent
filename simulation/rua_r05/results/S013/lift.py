"""Frozen prefix through the first blue lift only; no extrapolation to task end."""
from pathlib import Path
from hashlib import sha256
from math import dist
import json,sys
from r01_a11_score import SIDE
from rua_r05.task_evidence import window

root=Path(sys.argv[1])
hashes={}
def read(p,until):
    rows=[]
    h=sha256()
    with p.open('rb') as f:
        for line in f:
            h.update(line)
            row=json.loads(line)
            rows.append(row)
            if until(row):
                hashes[str(p.relative_to(root))]=h.hexdigest()
                return rows
    raise ValueError('missing boundary')
es=read(next(root.glob('?'*32+'.jsonl')),lambda r:r['kind']=='preflight' and r['turn']==75)
turn=0
moves=[]
for e in es:
    if e['kind']=='research_followup':start_id=e['state_id']
    if e['kind']=='preflight':turn=e['turn']
    if e['kind']=='receipt' and e['result'].get('status')=='motion_completed':
        moves.append((turn,e['result']))
start,=[x['body'] for i,x in moves if x['body']['id']==start_id]
assert [n for n,x in moves[-2:]]==[62,63]
close,lift=[x for n,x in moves[-2:]]
end=lift['body']
assert end['steps']==208
rows=read(root/'evaluation/a11.jsonl',lambda r:r['terminal'] and r['time']==end['time'])
rows=window(rows,start['time'],end['time'])
base=rows[0]['objects']
def valid(r):
    obj=r['objects']['21']
    return (not obj['links'] and obj['clearance']>0 and obj['xyz'][2]-base['21']['xyz'][2]>.03
            and {SIDE[g] for g,b,ok in r['fingers'] if b==21 and ok}=={0,1})
tail=[]
for r in reversed(rows):
    if not valid(r):break
    tail.append(r)
assert tail
times=sorted(set(r['time'] for r in tail))
last=rows[-1]['objects']['21']
pending=[e for e in es if e['kind']=='preflight' and e['turn'] in (64,75)]
assert len(pending)==2
print(json.dumps(dict(prefix_sha256=hashes,steps=end['steps'],end_s=end['time'],
    close=close['execution'],lift=lift['execution'],request=lift['physical_feedback']['request'],
    actual_tcp_change_mm=[(x-y)*1000 for x,y in zip(end['eef'],close['body']['eef'])],
    rise_mm=(last['xyz'][2]-base['21']['xyz'][2])*1000,clearance_mm=last['clearance']*1000,
    consecutive_over30_free_opposed_recorded_s=times[-1]-times[0],distinct_times=len(times),
    largest_interval_s=max(b-a for a,b in zip(times,times[1:])),
    prior_max_translation_mm=max(dist(r['objects']['19']['xyz'],base['19']['xyz'])*1000 for r in rows),
    prior_supported_all=all(1 in r['objects']['19']['links'] for r in rows),
    prior_contact_blue_samples=sum(19 in r['objects']['21']['links'] for r in rows),
    post_lift_tokens_64_to_74=pending[1]['spent']-pending[0]['spent'],
    post_lift_executions_64_to_74=sum(e['kind']=='execution' for e in es[es.index(pending[0]):]),
    scope='Ledger through preflight 75. Physics through end of operation 14 only. No final outcome inferred.'),indent=2))
