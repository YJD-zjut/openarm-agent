"""Offline source and receipt audit. No client, simulator or dispatch imports."""
from pathlib import Path
from collections import Counter
import hashlib
import json
import os
import sys
import subprocess
import time


def read(path):
    return json.loads(path.read_bytes())


def inspect(run, job):
    events=read(run/'events.json')
    output=[]
    tools=set()
    seen=set()
    outstanding={}
    for i,request in enumerate(events['requests']):
        packet=read(run/f'{i}.request.json')
        exposed={t['function']['name'] for t in packet['tools']}
        tools.update(exposed)
        wire_tools={m['tool_call_id']:m for m in packet['messages'] if m['role']=='tool'}
        for cid in list(outstanding):
            if cid in wire_tools:
                outstanding.pop(cid)['first_next_input']=i
        response=run/f'{i}.response.json'
        row=dict(turn=i,tools=sorted(exposed),usage=request.get('usage'),calls=[],
                 request_sha256=hashlib.sha256((run/f'{i}.request.json').read_bytes()).hexdigest())
        output.append(row)
        if not response.exists():
            row['delivery']='unknown'
            continue
        reply=read(response)
        rid=reply.get('client_request_id')
        if rid:
            assert rid not in seen and Path(rid).name==rid
            seen.add(rid)
            journal=job/'requests'/(rid+'.jsonl')
            trace=[json.loads(line) for line in journal.read_text().splitlines()]
            assert all(e['request_id']==rid for e in trace)
            samples=[e['worker_event'] for e in trace if e.get('worker_event')]
            notices=[w for w in samples if 'identity' not in w]
            assert all(w=={'phase':'accepted','generated_tokens':None} for w in notices)
            row['unattributed_accept_notices']=len(notices)
            samples=[w for w in samples if 'identity' in w]
            for w in samples:
                assert w['identity']['request_id']==rid
            row.update(request_id=rid,phases=sorted({w['phase'] for w in samples}),
                       local_events=[trace[0]['monotonic_ns'],trace[-1]['monotonic_ns']],
                       worker=next((w['identity']['worker_pid'] for w in samples),None),
                       generated_observed=max((w.get('generated_tokens',0) for w in samples),default=None))
        for choice in reply.get('choices',[]):
            for call in choice['message'].get('tool_calls') or []:
                f=call['function']
                cid=call['id']
                matching=[v for v in events['calls'] if v['i']==i and v['id']==cid]
                rec=dict(name=f['name'],advertised=f['name'] in exposed,id=cid,first_next_input=None)
                row['calls'].append(rec)
                if not matching:continue
                assert len(matching)==1 and matching[0]['tool']==f['name']
                result=matching[0]['result']
                rec.update(schema=matching[0]['schema'],reason=result.get('error') or result.get('reason'),
                           operation=result.get('operation_number'),snapshot=result.get('snapshot_id'),
                           status=result.get('status'),executed=result.get('executed'))
                if cid in outstanding:raise ValueError('ambiguous pending tool ID')
                outstanding[cid]=rec
    return dict(run=run.name,termination=events['termination'],sim_s=events['sim_s'],
                wall_s=events['wall_s'],tools=sorted(tools),journal_matches=len(seen),requests=output,
                used=dict(Counter(c['name'] for row in output for c in row['calls'])),
                scope='Tool ID in next client input indicates availability only. No inference of attention or effect.')


if __name__=='__main__':
    run,job=map(Path,sys.argv[1:])
    assert (job/'log').read_text().splitlines()[0].split()[-1]==run.name
    unit='evorua-R05M-'+job.name
    while subprocess.run(['systemctl','--user','is-active','--quiet',unit]).returncode==0:
        time.sleep(3)
    assert (job/'exit').is_file()
    summary=inspect(run,job)
    Path(os.environ['R04_OUTPUT'],'timeline.json').write_text(json.dumps(summary,indent=2,ensure_ascii=False))
    print(summary['termination'],summary['used'],summary['journal_matches'])
