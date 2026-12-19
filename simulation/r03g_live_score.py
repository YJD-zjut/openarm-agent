"""After-run only. Check handoff time, tool history and object independently."""
from r03g_compare import rows
from r03g_time import root,events,trace,SIDE
import json,sys,numpy as np

def audit(tag):
    d=root/tag
    log=events(tag)
    assert trace(tag)[:81]==trace('ES10')
    assert log[-1]['kind']=='end' and not log[-1]['unknown'] and not log[-1]['locked']
    clock=list(map(json.loads,(d/'clock.jsonl').read_bytes().splitlines()))
    samples={r['step']:r for r in clock if r['kind']=='sample'}
    writes={r['step']:r for r in clock if r['kind']=='input'}
    assert list(samples)==list(writes)==list(range(11,len(trace(tag))+1))
    manifest=json.loads((d/'files.json').read_bytes())
    first=json.loads((d/'1.wire.refs').read_bytes())
    frame=json.loads(first['messages'][2]['content'][0]['text'])
    capture=round(frame['time']/.05)
    assert samples[capture]['eef']==frame['eef']
    history=[]
    prev=None
    for e in log:
        if e['kind']!='g_current':continue
        i=e['turn']
        packet=e['packet']
        assert packet['wire']==manifest[f'{i}.wire'] and packet['response_sha']==manifest[f'{i}.response']
        wire=json.loads((d/f'{i}.wire.refs').read_bytes())
        if prev:
            tool,=[r for r in wire['messages'] if r['role']=='tool' and r['tool_call_id']==prev[0]]
            outcome=json.loads(tool['content'])
            if prev[1]=='observe':
                assert outcome['status']=='read'
                assert any(m['role']=='user' and isinstance(m['content'],list) and outcome['snapshot_id'] in str(m)
                           and len([a for a in m['content'] if a['type']=='image_url'])==2 for m in wire['messages'])
        prev=packet['call']
        history.append(dict(step=e['step'],name=prev[1] if prev else 'answer',tokens=packet['spent'],
            send_rel81_ms=(packet['send_ns']-samples[81]['ns'])/1e6,
            decision_ms=(packet['ready_ns']-packet['send_ns'])/1e6,
            arrival_to_consume_ms=(e['ns']-packet['ready_ns'])/1e6))
    raw=[r for r in rows(tag) if r['time']>=4.05-1e-9]
    def pos(n):
        v=next(r for r in raw if abs(r['time']-n*.05)<1e-8)
        return np.array(v['objects']['19']['xyz'])
    effects=[]
    for e in log:
        if e['kind']=='resolve_current' and e['tool']=='move':
            x=e['step']
            y,=[r['step'] for r in log if r['kind']=='outcome_current' and r['turn']==e['turn']]
            effects.append(dict(start=x,end=y,delta_mm=((pos(y)-pos(x))*1000).tolist()))
    return dict(turns=history,first_frame_step=capture,moves=effects,object_mm=((pos(len(trace(tag)))-pos(81))*1000).tolist(),
                n=len(raw),opposed_air=sum(not r['objects']['19']['links'] and {SIDE[g] for g,j,ok in r['fingers'] if ok and j==19}=={0,1} for r in raw),
                clearance_min_mm=min(r['objects']['19']['clearance'] for r in raw)*1000,
                max_lag_ms=max(v['ns']-v['due_ns'] for v in writes.values())/1e6)
if __name__=='__main__':
    if not __debug__:raise RuntimeError()
    for t in sys.argv[1:]:
        out=audit(t)
        print(t,out['object_mm'],out['moves'],out['n'],out['opposed_air'],out['max_lag_ms'])
        (root/(t+'-live.json')).write_text(json.dumps(out,indent=2))
