"""Review the two close attempts and paired transport forks without resimulation."""
from .contrast14 import OUT,load
import json
from math import dist

def physical(p):
    return {k:p[k] for k in ('objects','time','index','terminal','fingers','pads','tcp','pairs','action','ctrl','basis')}

def independently(tag):
    c=load('R06'+tag)
    ops=c['ops'];points=c['points']
    rel,=[o for o in ops if o['action']=='release' and o['start']==129]
    assert len([o for o in ops if o['action']=='release'])==2
    assert [o['receipt']['execution'] for o in ops[1:]]==[r['execution'] for r in c['log'] if r['kind']=='dispatch']
    key=rel['receipt']['execution']
    release=[x for x in points if x['key']==[key,rel['revision']]]
    cut=points.index(release[0])
    assert release==points[cut:cut+len(release)]
    assert len(release)==rel['receipt']['steps']*25+1 and release[-1]['terminal']
    for x,r in zip(release,rel['samples'],strict=True):
        assert [*x['index'],x['time'],x['fingers']]==r[:4]
    def table(x):
        state=1 in x['objects']['19']['links']
        assert state==any(set(edge[2:4])=={1,19} for edge in x['pairs'])
        return state
    def xyz(x):return x['objects']['19']['xyz']
    first=min((i for i,v in enumerate(release) if not table(v) and
               len({int(g>=16) for g,b,ok in v['fingers'] if b==19 and ok})<2),default=None)
    result=dict(run=c['run'],integrity=c['integrity'],release=rel['receipt'],command=rel['cmd'],
           before=cut,samples=len(release),no_table=sum(not table(x) for x in release),
           peak_clearance_mm=1000*max(x['objects']['19']['clearance'] for x in release),
           first_unpaired_no_table=release[first]['index'] if first is not None else None)
    if tag!='S022':
        assert all(o['receipt']['status']=='segment_finished' for o in ops)
        assert first is None and ops[-1]['action']=='move' and ops[-1]['start']==rel['end']
        w=points[cut+len(release)-1:]
        assert len(w)==ops[-1]['receipt']['steps']*25+2
        assert all(table(x) and x['fingers']==[] and not x['error'] for x in w)
        result.update(withdraw_s=w[-1]['time']-w[0]['time'],
             tcp_mm=1000*dist(w[0]['tcp'],w[-1]['tcp']),
             peak_target_drift_mm=1000*max(dist(xyz(w[0]),xyz(x)) for x in w))
    else:
        assert result['first_unpaired_no_table']==rel['receipt']['first']['sample']
        assert rel['receipt']['status']=='unknown'
    return c,result

s,source=independently('S022')
def msg(n,kind):
    r=json.loads(s['content'][s['run']+f'/{n}.'+kind])
    return r['messages'] if kind=='wire' else r['choices'][0]['message']
report={'S022':source}
attempts=[]
for i,turn in [(2,6),(5,14)]:
    op=s['ops'][i];ex=op['receipt']['execution']
    pts=[p for p in s['points'] if p['key'][0]==ex]
    assert op['action']=='close' and len(pts)==op['receipt']['steps']*25+1
    call,=msg(turn,'response')['tool_calls']
    assert json.loads(call['function']['arguments'])['command']=='close'
    receipt,=[m for m in msg(turn+1,'wire') if m.get('tool_call_id')==call['id']]
    body=json.loads(receipt['content'])
    assert body['execution']==ex and body['status']=='motion_completed'
    checks=body['body']['contact_checks']
    bilateral=sum(len({int(g>=16) for g,b,ok in p['fingers'] if ok and b==19})==2 for p in pts)
    attempts.append(dict(turn=turn,execution=ex,confirmed_checks=checks,body_gap_mm=1000*body['body']['gap_m'],
                last_tcp_z_mm=1000*pts[-1]['tcp'][2],both_count=bilateral,
                samples_any_contact=sum(bool(p['fingers']) for p in pts)))
report['closes']=attempts
report['between']={n:[v['function']['name'] for v in msg(n,'response').get('tool_calls',[])] for n in range(7,14)}
assert attempts[0]['samples_any_contact']==0 and attempts[1]['both_count']>0
assert attempts[0]['confirmed_checks']['empty'] and not attempts[1]['confirmed_checks']['empty']
print(attempts,flush=True)
cut=source['before']
ref=list(map(physical,s['points']))
prior=None
for tag,mode in [('D012','hand_or_table'),('D013','supported_open')]:
    c,r=independently(tag)
    assert r['before']==cut and r['command']==dict(source['command'],release_control='zero_increment',release_continuity=mode)
    assert [x['cmd'] for x in c['ops'][:-2]]==[x['cmd'] for x in s['ops'][:-1]]
    rows=list(map(physical,c['points']))
    assert rows[:cut]==ref[:cut]
    if prior is not None:assert prior==rows
    prior=rows
    r['first_different_fields']=next(dict(index=a['index'],fields=[k for k in a if a[k]!=b[k]])
          for a,b in zip(ref[cut:],rows[cut:]) if a!=b)
    report[tag]=r
    print(tag,r['withdraw_s'],r['tcp_mm'],r['peak_target_drift_mm'],r['first_different_fields'],flush=True)
report['same_fork_fields']=len(prior)
(OUT/'result.json').write_text(json.dumps(report,indent=2,allow_nan=False))
