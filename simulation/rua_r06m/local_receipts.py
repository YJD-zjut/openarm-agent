"""Bind the final local E04 episode to local journal events. No network calls."""
import os
from pathlib import Path
import json

from rua_r05m.session_binding import check_identity,check_progress,fingerprint
from .request_lifecycle import audit

out=Path(os.environ['R04_OUTPUT'])
job=out.parent/'M05-R06E04'
run='R05M-M05-R06E04'
root=Path.home()/'evorua-r06-i03-fixed/simulation/runs/50196b19cf954b949147f46382f3b97b'
journal=job/'requests'
episode=json.loads((root/'events.json').read_bytes())
assert episode['termination']=='delivery_unknown'
paths=list(journal.glob('*.jsonl'))
report=audit(paths,run)
(out/'lifecycle.json').write_text(json.dumps(report,indent=2))
print(report['summary'],flush=True)
assert len(paths)==len(list(root.glob('*.response.json')))==len(list(root.glob('*.request.json')))
records={}
for i in range(len(paths)):
    request,reply=[json.loads((root/f'{i}.{kind}.json').read_bytes()) for kind in ('request','response')]
    rid=reply['client_request_id']
    assert rid not in records
    history=[json.loads(line) for line in (journal/(rid+'.jsonl')).read_text().splitlines()]
    assert all(h['request_id']==rid for h in history)
    post,accepted=history[:2]
    assert post['event']=='post_intent' and post['run_id']==run and accepted['event']=='accepted'
    assert post['payload_fingerprint']==fingerprint(dict(request,client_request_id=rid))
    ident=accepted['identity']
    check_identity(ident,rid,run,post['endpoint'])
    end=history[-1]
    prior=None
    for item in history[2:-1]:
        if item['event']!='sample':continue
        ev=item['worker_event']
        check_progress(dict(identity=ident,progress=ev,response=None),ident,prior)
        prior=ev
    usage=None
    if end['event']=='transport_response':
        raw={k:v for k,v in reply.items() if k!='delivery'}
        assert fingerprint(raw)==end['response_fingerprint']
        check_progress(dict(identity=ident,progress=prior,response=raw),ident)
        usage=reply['usage']
        assert usage==episode['requests'][i]['usage']
    else:
        assert i==len(paths)-1 and end['event']=='unresolved' and end['automatic_resubmission'] is False
        assert reply['delivery']=='unknown' and reply['transport']==end['cause']
    records[rid]=dict(turn=i,identity=ident,usage=usage,last=prior,terminal=end['event'],
                      elapsed_local_s=(end['monotonic_ns']-post['monotonic_ns'])/1e9)
summary=dict(run=root.name,client=run,requests=len(records),
             tokens=sum(x['usage']['total_tokens'] for x in records.values() if x['usage']),
             unknown=[k for k,v in records.items() if v['usage'] is None],
             remote_terminal=None,remote_cleanup=None)
print(summary)
(out/'matched.json').write_text(json.dumps(dict(summary=summary,items=records),indent=2))
