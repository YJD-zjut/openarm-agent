"""Offline physical and optical boundaries. No dispatch."""
from hashlib import sha256
from math import dist
import gzip,json
from .contrast14 import OUT,SRC,load


def digest(tag):
    line,=[l for l in (SRC/tag/'originals.sha256').read_text().splitlines() if l.endswith('/evaluation/trace.jsonl')]
    return line.split()[0]


d=load('R06D008')
log=d['log']
def one(kind):
    row,=[e for e in log if e['kind']==kind]
    return row

trace=gzip.decompress((SRC/'R06D008/trace.jsonl.gz').read_bytes())
assert sha256(trace).hexdigest()==digest('R06D008')
rows=trace.splitlines(keepends=True)
assert [json.loads(x)['step'] for x in rows]==list(range(1,124))
prefix=sha256(b''.join(rows[:110])).hexdigest()
assert prefix==json.loads((SRC/'R06D008/measure.json').read_bytes())['prefix_sha256']
other=load('R06D002')
def through_brake(trial):
    result=[]
    for op in trial['ops']:
        if op['end']>110:break
        samples=[p for p in trial['points'] if p['key'][0]==op['receipt']['execution']]
        assert len(samples)==op['receipt']['steps']*25+1 and samples[-1]['terminal']
        result.extend([{k:v for k,v in p.items() if k!='key'} for p in samples])
    assert len(result)==2760
    return result
assert through_brake(d)==through_brake(other)
index={e['id']:e for e in log}
writes=[e for e in log if e['kind']=='dispatch']
ids=[e['execution'] for e in writes]
assert ids==[o['receipt']['execution'] for o in d['ops'][1:]]
calls=[index[index[i]['decision']]['intent']['call_id'] for i in ids]
assert 'stale' not in calls
stale,=[e for e in log if e['kind']=='receipt' and e['call_id']=='stale']
assert stale['result']['dispatched'] is False and stale['result']['status']=='not_started'
assert one('maintenance_outcome')['wall_ns']<one('monitor_expired')['wall_ns']<stale['wall_ns']<writes[-1]['wall_ns']
clock=list(map(json.loads,d['content'][d['run']+'/clock.jsonl'].splitlines()))
seen,=[r for r in clock if r['kind']=='watch_sample' and r['changed']]
brake,=[r for r in clock if r['kind']=='revoke']
assert seen['execution']==brake['execution']==ids[-3] and seen['ns']<=brake['ns']
reference=one('monitor_attached')['request']['spec']
windows=[]
for key,kind in zip(ids[-3:],('monitor_witness_outcome','maintenance_outcome','monitor_witness_successor'),strict=True):
    event=one(kind)
    assert event['result']['execution']==key
    samples=[r for r in d['points'] if r['key'][0]==key]
    before=d['points'][d['points'].index(samples[0])-1]
    assert before['terminal'] and samples[-1]['terminal'] and not any(x['error'] for x in samples)
    def position(p):return p['objects']['19']['xyz']
    last=samples[-1]
    prev=next(p for p in reversed(samples) if p['time']<last['time'])
    windows.append(dict(kind=kind,call=calls[ids.index(key)],status=event['result']['status'],
        samples=len(samples),span_s=last['time']-before['time'],
        tcp_reported_mm_s=1000*dist(event['current']['grip_site_velocity_world_m_s'],[0]*3),
        tcp_last_interval_mm_s=1000*dist(last['tcp'],prev['tcp'])/(last['time']-prev['time']),
        target_dy_mm=1000*(position(last)[1]-position(before)[1]),
        max_displacement_mm=1000*max(dist(position(x),position(before)) for x in samples),
        min_clearance_mm=1000*min(x['objects']['19']['clearance'] for x in samples),
        bilateral_samples=sum({int(g>=16) for g,b,ok in x['fingers'] if b==19 and ok}=={0,1} for x in samples)))
report=dict(run=d['run'],integrity=d['integrity'],prefix110_sha=prefix,matched_a11_samples=2760,d002_full_trace_prefix_verified=None,initial=reference,
            trigger=seen,stale=stale,windows=windows,confirmed_rest=None)
(OUT/'result.json').write_text(json.dumps(report,indent=2))
print(windows)
