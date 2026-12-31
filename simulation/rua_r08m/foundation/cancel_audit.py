"""Offline reconciliation after intentional operator interruption on a dedicated backend."""
from pathlib import Path
import json
import hashlib
import os
import sys
from collections import Counter
from rua_r08m.receipts import read, lines


def cancelled(run, client, post):
    assert (client/'exit').read_text().split()[-1]=='0'
    assert (post/'exit').read_text().split()[-1]=='1'
    out=Path(os.environ['R04_OUTPUT'])
    registry={p.stem:p for p in (client/'requests').glob('*.jsonl')}
    terminal=read(run/'events.json')
    assert terminal['termination']=='delivery_unknown'
    wire=post/'vlm-server/service'
    reqs=sorted(run.glob('[0-9]*.request.json'),key=lambda f:int(f.name.split('.')[0]))
    assert len(terminal['requests'])==len(reqs)==len(registry)
    assert {v.name.split('.')[0] for v in wire.glob('*.wire.json')}==set(registry)
    seen=set()
    rows=[]
    for i,f in enumerate(reqs):
        assert f.name==f'{i}.request.json'
        r=read(run/f'{i}.response.json')
        rid=r['client_request_id']
        assert rid not in seen
        seen.add(rid)
        log,short=lines(registry[rid])
        key=read(wire/(rid+'.identity.json'))
        assert not short and log[1]['identity']==key and all(x['request_id']==rid for x in log)
        assert key['run_id']=='R05M-'+client.name and key['request_id']==rid
        assert read(wire/(rid+'.wire.json'))==dict(read(f),client_request_id=rid)
        folder=wire/'requests'/rid
        records=lines(folder/'events.jsonl')[0]
        resources=lines(folder/'resources.jsonl')[0]
        assert all(x['identity']==key for x in records+resources)
        row=dict(turn=i,rid=rid,phase=records[-1]['phase'],usage=r.get('usage'),
                 last_client=log[-1]['event'],client_s=(log[-1]['monotonic_ns']-log[0]['monotonic_ns'])*1e-9,
                 peak_allocated=max(x['allocator']['allocated_bytes.all.peak'] for x in resources))
        if i+1==len(reqs):
            c=read(wire/(rid+'.cancelled.json'))
            assert c==read(client/'incident'/(rid+'.result.json'))
            assert c['identity']==key and c['worker_reaped'] and not c['generation_complete']
            assert row['last_client']=='unresolved' and r['delivery']=='unknown' and not row['usage']
            assert not (wire/(rid+'.response.json')).exists()
            row['terminal']='cancelled_during_'+row['phase']
        else:
            assert row['last_client']=='transport_response' and r['delivery']=='reply_received'
            assert row['phase']=='completed' and key['bridge_id']==r['bridge_request_id']
            assert read(wire/(rid+'.response.json'))=={k:v for k,v in r.items() if k!='delivery'}
            ids=[]
            for z in lines(folder/'tokens.jsonl')[0]:
                assert len(ids)==z['start'] and z['partial']
                ids.extend(z['token_ids'])
            assert ids==r['token_ids'] and len(ids)==r['usage']['completion_tokens']
            row['terminal']='completed'
            row['outputs']=[dict(tool=c['function']['name'],id=c['id'],args_sha=hashlib.sha256(
                c['function']['arguments'].encode()).hexdigest()) for c in (r['choices'][0]['message'].get('tool_calls') or [])]
        rows.append(row)
    assert seen==set(registry)
    manifest=(post/'original.sha256').read_text().splitlines()
    for line in manifest:
        h,name=line.split('  ',1)
        assert hashlib.sha256((run/name).read_bytes()).hexdigest()==h
    assert len(manifest)==sum(f.is_file() for f in run.rglob('*'))
    completed=[r for r in rows if r['terminal']=='completed']
    flat=[v for r in completed for v in r['outputs']]
    assert len(flat)==len(terminal['calls'])
    for a,b in zip(flat,terminal['calls'],strict=True):
        assert a['id']==b['id'] and a['tool']==b['tool']
    usage={k:sum(r['usage'][k] for r in completed) for k in ('prompt_tokens','completion_tokens','total_tokens')}
    summary=dict(run=run.name,requests=len(rows),complete=len(completed),unknown_client=rows[-1]['rid'],
                 cancelled=True,terminal=terminal['termination'],client_exit=0,post_exit=1,
                 validated_files=len(manifest),known_usage=usage,unknown_usage=[rows[-1]['rid']],
                 peak_allocated=max(v['peak_allocated'] for v in rows),wall_s=terminal['wall_s'],
                 ops=len(read(run/'operations.json')),tool_counts=dict(Counter(v['tool'] for v in flat)),
                 unique_calls=len(set((v['tool'],v['args_sha']) for v in flat)),
                 invalid=sum(r['result'].get('error')=='invalid_arguments' for r in terminal['calls']))
    print(json.dumps(summary),flush=True)
    (out/'reconciliation.json').write_text(json.dumps(dict(summary=summary,rows=rows),indent=1))


if __name__=='__main__':
    cancelled(*map(Path,sys.argv[1:4]))
