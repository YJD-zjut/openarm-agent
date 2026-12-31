"""Read-only controls with the original E8 bytes. No server or simulation."""
import json
import os
from pathlib import Path
import sys
from types import SimpleNamespace
from rua_r05m.session_binding import BoundService
from rua_r08m.receipts import audit, read, lines
from .native import Native
from .refusal import confirmed


def main(jobs,p):
    client=jobs/'M05-R08E8'
    post=jobs/'M05-R08POST8'
    out=Path(os.environ['R04_OUTPUT'])
    raw=audit(client,post,p,refusals=True,semantic=jobs/'M05-R08END8/semantic-audit.json')
    assert raw['summary']['service_phases']=={'completed':8,'format_error':1}
    r=read(p/'8.response.json')
    j,_=lines(client/'requests'/(r['client_request_id']+'.jsonl'))
    assert j[-1]['event']=='transport_response'
    b=object.__new__(BoundService)
    b.last_request_id=r['client_request_id']
    b.seen={r['bridge_request_id']}
    b.endpoint=j[0]['endpoint']
    b.run_id=j[0]['run_id']
    b.blocked=True
    b.latest_progress=j[-2]['worker_event']
    assert confirmed(b,r)
    bad=[dict(delivery='unknown'),dict(error='generation_truncated'),dict(error='delivery_unknown'),
         dict(error='accounting_error'),dict(choices=[]),dict(usage=None),dict(stop='length'),
         dict(client_request_id='stale'),dict(bridge_request_id='other'),dict(token_ids=[]),
         dict(generation_complete=False),dict(partial=True),dict(service_terminal=True),
         dict(raw_with_special='not terminated'),dict(profile='other'),dict(revision='other')]
    assert not any(confirmed(b,r|x) for x in bad)
    assert not confirmed(b,read(p/'7.response.json'))
    original=b.latest_progress
    for patch in (dict(generated_tokens=len(r['token_ids'])-1),dict(identity={}),dict(phase='decode')):
        b.latest_progress=original|patch
        assert not confirmed(b,r)
    b.latest_progress=original
    trace=[]
    stub=object.__new__(Native)
    stub.model=b
    stub.active=stub.terminal=None
    stub.sim=SimpleNamespace(locked=True)
    stub.owner=SimpleNamespace(isolated=False)
    stub.emit=lambda event,**d:trace.append(dict(event=event,**d))
    h=[]
    assert not stub.rejected_output(8,r,h) and b.blocked
    stub.sim.locked=False
    stub.owner.isolated=True
    assert not stub.rejected_output(8,r,h) and b.blocked
    stub.owner.isolated=False
    assert stub.rejected_output(8,r,h) and not b.blocked
    assert not stub.rejected_output(8,r,h) and len(h)==len(trace)==1
    text=h[0]['content'][0]['text']
    assert '<' not in text and '0.355 - 0.478' in text and not h[0].get('tool_calls')
    (out/'e8-balance.json').write_text(json.dumps(dict(**raw,negative_patches=bad,
        notice=h,trace=trace),indent=2))
    print(raw['summary']['charged_known'],len(bad),'patches and terminal guards passed')


if __name__=='__main__':
    main(*map(Path,sys.argv[1:]))
