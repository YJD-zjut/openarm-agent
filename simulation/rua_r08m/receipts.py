"""Reconcile client and worker WITHOUT filling missing deliveries. No RPC or action."""
import json
import os
import sys
from pathlib import Path
from collections import Counter
from hashlib import sha256


def read(p):
    return json.loads(p.read_bytes())


def lines(p, partial=False):
    data = p.read_bytes().splitlines(keepends=True)
    truncated = bool(data and not data[-1].endswith(b'\n'))
    if truncated:
        assert partial
        data.pop()
    return list(map(json.loads,data)),truncated


def one(rows):
    value, = rows
    return value


def audit(client, post, run, broken=False, *, refusals=False, semantic=None):
    service = post/'vlm-server/service'
    key = read(client/'request')['id']
    registry = {}
    for p in (client/'requests').glob('*.jsonl'):
        journal, short = lines(p,broken)
        assert all(x['request_id']==p.stem for x in journal)
        assert journal[0]['event']=='post_intent' and journal[0]['run_id']==key
        assert journal[1]['event']=='accepted'
        registry[p.stem] = (journal,short)
    assert set(registry)=={p.name[:-10] for p in service.glob('*.wire.json')}
    reqs=sorted(run.glob('[0-9]*.request.json'), key=lambda p:int(p.name.split('.')[0]))
    assert len(registry)==len(reqs)
    used=set()
    rows=[]
    for i,p in enumerate(reqs):
        assert p.name==f'{i}.request.json'
        q=read(p)
        response=run/f'{i}.response.json'
        missing=broken and i==len(reqs)-1
        if missing:
            rid=one(set(registry)-used)
            assert response.stat().st_size==0
        else:
            r=read(response)
            assert r['delivery']=='reply_received'
            rid=r['client_request_id']
        assert rid not in used
        used.add(rid)
        journal,short=registry[rid]
        ident=read(service/(rid+'.identity.json'))
        assert journal[1]['identity']==ident and ident['run_id']==key and ident['request_id']==rid
        assert all(ident[k]==v for k,v in journal[0]['endpoint'].items())
        assert read(service/(rid+'.wire.json'))==dict(q,client_request_id=rid)
        folder=service/'requests'/rid
        events=lines(folder/'events.jsonl')[0]
        resources=lines(folder/'resources.jsonl')[0]
        assert all(x['identity']==ident for x in events+resources)
        assert [e['monotonic_ns'] for e in events]==sorted(e['monotonic_ns'] for e in events)
        by=lambda name:one(x for x in events if x['phase']==name)
        prep=by('prefill_started')
        first=by('first_token')
        stamp=read(service/(rid+'.prefill.json'))
        assert stamp['identity']==ident and stamp['prompt_length']==prep['prompt_tokens']
        offset=0
        tokens=[]
        for t in lines(folder/'tokens.jsonl')[0]:
            assert t['partial'] and t['start']==offset
            offset+=len(t['token_ids'])
            tokens.extend(t['token_ids'])
        local_delivery=journal[-1]['event']=='transport_response'
        assert local_delivery==bool(not missing)
        if not missing:
            assert not short
        end=events[-1]
        worker_path=service/(rid+'.response.json')
        if worker_path.is_file():
            reply=read(worker_path)
            malformed=False
            if refusals and reply.get('error')=='format_error':
                from .foundation.refusal import parser_refusal
                assert parser_refusal(reply)
                malformed=True
            assert end['phase']==('failed' if malformed else 'completed') and reply['client_request_id']==rid
            assert ident['bridge_id']==reply['bridge_request_id']
            assert reply['token_ids']==tokens and len(tokens)==reply['usage']['completion_tokens']
            assert reply['usage']['prompt_tokens']==prep['prompt_tokens']
            if not missing:
                assert reply=={k:v for k,v in r.items() if k!='delivery'}
            phase='format_error' if malformed else 'completed'
            usage=reply['usage']
            tool_names=[] if malformed else [v['function']['name']for v in reply['choices'][0]['message'].get('tool_calls') or []]
        else:
            cancelled=read(service/(rid+'.cancelled.json'))
            assert missing and cancelled['identity']==ident and cancelled['worker_reaped']
            assert cancelled['phase']=='cancelled' and not cancelled['generation_complete']
            assert cancelled['usage'] is None and end['phase']=='decode'
            phase='cancelled'
            usage=None
            tool_names=None
        def delta(a,b):
            return (b['monotonic_ns']-a['monotonic_ns'])*1.e-9
        alloc=[v['allocator'] for v in resources]
        rows.append(dict(turn=i,request_id=rid,bridge=ident['bridge_id'],service=ident['service_id'],
            prompt_sha=stamp['ids_sha256'],template_sha=stamp['template_sha256'],
            phase=phase,client='reply_received' if local_delivery else 'delivery_unknown',
            journal_fragment=short,usage=usage,partial_token_rows_total=offset,
            observed_prompt=prep['prompt_tokens'],last_observed_generated=end.get('generated_tokens'),
            prefill_first_s=delta(prep,first),submit_first_s=delta(events[0],first),
            after_first_observed_s=delta(first,end),server_observed_s=delta(events[0],end),
            client_span_s=delta(journal[0],journal[-1]),client_start_ns=journal[0]['monotonic_ns'],
            client_seen_to_ns=journal[-1]['monotonic_ns'],worker_tools=tool_names,
            allocated_high=max(x['allocated_bytes.all.peak'] for x in alloc),
            reserved_high=max(x['reserved_bytes.all.peak'] for x in alloc),
            allocation_retries_counter=max(x['num_alloc_retries'] for x in alloc),
            oom_counter=max(x['num_ooms'] for x in alloc)))
    assert used==set(registry)
    assert {p.name[:-14] for p in service.glob('*.response.json')}=={r['request_id']for r in rows if r['usage']}
    sam=read(semantic if semantic is not None else post/'semantic-audit.json')
    assert sam['run']==run.name and all(x['disposition']=='completed_client_reply' for x in sam['requests'])
    def total(items):
        items=list(items)
        return dict(count=len(items),**{k:sum(v['usage'][k] for v in items)
                  for k in ('prompt_tokens','completion_tokens','total_tokens')})
    complete=[v for v in rows if v['usage']]
    delivered=[v for v in rows if v['client']=='reply_received']
    brief=dict(run=run.name,job=key,requests=len(rows),charged_known=total(complete),client_received=total(delivered),
        unknown_charges=[r['request_id']for r in rows if not r['usage']],
        unknown_deliveries=[r['request_id']for r in rows if r['client']!='reply_received'],
        service_phases=dict(Counter(r['phase']for r in rows)),
        first_post_to_last_client_evidence_s=(rows[-1]['client_seen_to_ns']-rows[0]['client_start_ns'])*1.e-9,
        sam_calls=len(sam['requests']),sam_inference_s=sum(x['inference_s']for x in sam['requests']),
        max_prompt=max(v['observed_prompt']for v in rows),
        peaks={k:max(v[k]for v in rows)for k in ('allocated_high','reserved_high','allocation_retries_counter','oom_counter')},
        duration_s={k:sum(r[k]for r in rows) for k in ('prefill_first_s','submit_first_s','after_first_observed_s','client_span_s','server_observed_s')})
    return dict(summary=brief,rows=rows,scope='Only complete JSON lines. Worker tooling is a proposal. Observed time stops '
        'at last available event on each independent clock. No filling missing usage, dispatch, effect or stop. '
        'Peak counters are sampled allocator observations; retries are not summed. No measured KV reuse.')


if __name__=='__main__':
    jobs=Path(sys.argv[1])
    for n,source in enumerate(sys.argv[2:],1):
        if source=='-':
            continue
        broken=n in (3,4)
        data=audit(jobs/f'M05-R08E{n}',jobs/('M05-R08'+('COPY' if broken else 'POST')+str(n)),Path(source),broken)
        path=Path(os.environ['R04_OUTPUT'])/f'E{n}.json'
        path.write_text(json.dumps(data,allow_nan=False,indent=2))
        print(n,data['summary']['requests'],data['summary']['client_received'],data['summary']['service_phases'],flush=True)
