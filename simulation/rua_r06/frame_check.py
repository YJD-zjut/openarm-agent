"""Offline raw-frame handoff: bind request, exposure, feedback and subsequent first input."""
import json
import sys
from pathlib import Path
from hashlib import sha256
from r04_event import tap
from rua_r06.reconcile import lines, check
from rua_r06.watch import caption, render, review_step


def measure(root):
    ev=lines(next(root.glob('?'*32+'.jsonl')))
    attempts=[a for a in ev if a['kind']=='watch_result']
    if not attempts or attempts[0].get('status')!='frame':
        return {'opportunity':'no frame'}
    a,=attempts
    begin,=[e for e in ev if e['kind']=='watch_start']
    end,=[e for e in ev if e['kind']=='watch_return']
    check(begin['task']==a['task'] and begin['call_id']==a['call_id']==end['call_id'],'identity')
    rc,=[e for e in ev if e['kind']=='receipt' and e['call_id']==a['call_id']]
    key=rc['result'].get('execution')
    if not key or not a['projected']:
        return dict(opportunity='not projected',receipt=rc['result']['status'])
    clock=lines(root/'clock.jsonl')
    i,=[i for i,c in enumerate(clock) if c['kind']=='pacing_boundary' and c['execution']==key]
    j=next((k for k in range(i+1,len(clock)) if clock[k]['kind']=='pacing_boundary'),len(clock))
    span=clock[i:j]
    last=lambda k:max(c['ns'] for c in span if c['kind']==k)
    pub,=[c for c in span if c['kind']=='publish' and c['step']==a['step']]
    src=tap(root/f"r05-frame-{a['step']}.npz",root.name,received_ns=a['received_ns'])
    check(src['step']==a['step']==review_step(span[0]['step'],begin['mode']) and
          src['capture_ns']==a['capture_ns'] and src['sim_s']==pub['sim'] and
          src['evidence']==a['evidence'],'publication')
    check(begin['started_ns']<=a['capture_ns']<=pub['ns']<=rc['wall_ns']<=end['returned_ns'],'interval')
    pic=render(root,src)
    pic['content'][0]['text']=caption(src)+pic['content'][0]['text']
    matches=[]
    for req in ev:
        if req['kind']!='preflight':continue
        raw=(root/f"{req['turn']}.wire").read_bytes()
        check(sha256(raw).hexdigest()==req['wire'],'wire')
        msgs=json.loads(raw)['messages']
        if pic not in msgs:continue
        check(req['wall_ns']>=a['wall_ns']>=a['ready_ns']>=a['received_ns'],'clock')
        if not matches:
            tool,=[json.loads(m['content']) for m in msgs if m.get('tool_call_id')==a['call_id']]
            check(tool['body']['contact_checks']==rc['result']['body']['contact_checks'],'contact receipt')
        matches.append(req['turn'])
    samples=[s for s in lines(root/'evaluation/a11.jsonl') if s['key'][0]==key]
    snap,=[s for s in samples if s['time']==pub['sim']]
    first=next((s for s in samples if any(x[1]==19 for x in s['fingers'])),None)
    return dict(execution=key,mode=begin['mode'],step=a['step'],exposure_s=pub['sim'],
                fingers_at_exposure=snap['fingers'],support_links=snap['objects']['19']['links'],
                first_target_contact_relative_ms=None if not first else (first['time']-pub['sim'])*1000,
                ready_relative_ms={k:(a['ready_ns']-v)/1e6 for k,v in
                    dict(last_input=last('input'),last_sample=last('sample'),returned=end['returned_ns']).items()},
                delivered=matches,physical_receipt=rc['result']['body']['contact_checks'],
                next_first_input_ns=next((x['ns'] for x in clock[j:] if x['kind']=='input'),None),
                causal_adoption=None)


if __name__=='__main__':
    print(json.dumps(measure(Path(sys.argv[1])),indent=2,allow_nan=False))
