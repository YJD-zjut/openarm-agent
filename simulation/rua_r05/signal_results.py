"""Offline readout of pre-registered D008–013 conditional successor trials."""
from pathlib import Path
from hashlib import sha256
import json
from r04b_tasks_score import motion


def timing(packet,start,end):
    send,response,ready=(packet.get(k)for k in ('send_ns','response_ns','ready_ns'))
    capture=packet.get('source',{}).get('capture_ns')
    if any(type(x)is not int or x<=0 for x in (send,response,ready,start,end)):
        return dict(known=False,reason='missing comparable client/prefix timestamps')
    if not(send<=response<=ready and start<=end):raise ValueError('timing order')
    captured=None if capture is None else start<=capture<=end
    return dict(known=True,prefix_start_ns=start,prefix_end_ns=end,
        request_send_ns=send,response_received_ns=response,intent_ready_ns=ready,
        request_interval_overlap_prefix_s=max(0,min(response,end)-max(send,start))/1e9,
        source_captured_within_prefix=captured,ready_within_prefix=start<=ready<=end,
        new_capture_and_ready_within_prefix=bool(captured and capture<=send and start<=ready<=end),
        scope='Temporal evidence only, including request/queue/transport. Not relevance, semantic correctness, actuation, model-only inference time or task value.')


def summarize(base,cases=None):
    base=Path(base);rows=[]
    if cases is None:
        from rua_r05.signal_trial import CASES
        cases=CASES
    for tag,(condition,mode) in cases.items():
        log=base/'runs/r05-jobs'/f'{tag}.log'
        root=Path(log.read_text().splitlines()[0])
        ledger,=root.glob('?'*32+'.jsonl')
        raw=ledger.read_bytes();es=list(map(json.loads,raw.splitlines()))
        assert es[-1]['kind']=='end' and not es[-1]['locked'] and not es[-1]['unknown']
        consume,=[e for e in es if e['kind']=='watch_consume']
        result=consume['review'];assert consume['mode']==mode
        packet=result['packet'];source=packet['source']
        clock=list(map(json.loads,(root/'clock.jsonl').read_bytes().splitlines()))
        samples=[c for c in clock if c['kind']=='sample']
        prefix=max(c['ns'] for c in samples if c['step']==81)
        start=min(c['ns'] for c in clock if c['kind']=='input'and c['step']==11)
        last_before=max((c['step'] for c in samples if c['ns']<=result['ready_ns']),default=None)
        response_files=sorted(root.glob('*.response'),key=lambda p:int(p.stem))
        cost=[json.loads(p.read_bytes())['usage'] for p in response_files]
        observed=[]
        for file in response_files:
            v=json.loads(file.read_bytes());w=json.loads(file.with_suffix('.wire').read_bytes())
            message=v['choices'][0]['message']
            observed.append(dict(turn=int(file.stem),requested_reasoning_effort=w.get('reasoning_effort'),
                actual_model=v.get('model'),reasoning_content_characters=len(message.get('reasoning_content')or ''),
                completion_details=v['usage'].get('completion_tokens_details'),finish_reason=v['choices'][0]['finish_reason']))
        physical=list(map(json.loads,(root/'evaluation/a11.jsonl').read_bytes().splitlines()))
        final=motion(physical)
        endtime=next(c['sim'] for c in samples if c['step']==consume['step'])
        before=next(r for r in physical if r['terminal'] and r['time']==endtime)
        after=physical[-1]
        transfer=[a-b for a,b in zip(after['objects']['19']['xyz'],before['objects']['19']['xyz'])]
        rows.append(dict(tag=tag,run=root.name,condition=condition,mode=mode,
             initial=[e['packet']['call'] for e in es if e['kind']=='watch_initial'],
             history=result['history'],selected=result['disposition'],final_call=packet['call'],
             observed_step=source['step'],capture_ns=source['capture_ns'],
             timing=timing(packet,start,prefix),reasoning_observations=observed,
             ready_ns=result['ready_ns'],prefix_end_ns=prefix,
             ready_minus_prefix_end_s=(result['ready_ns']-prefix)/1e9,
             consumed_minus_ready_s=(consume['ns']-result['ready_ns'])/1e9,
             last_physical_sample_before_ready=last_before,consumed_step=consume['step'],
             object_delta_after_handoff_m=transfer,physical=final,root_tokens=sum(c['total_tokens'] for c in cost),
             source_wire=packet['wire'],
             outcome=[e for e in es if e['kind']in('watch_outcome','watch_withdrawn')],
             sha256={p.name:sha256(p.read_bytes()).hexdigest()for p in (ledger,root/'clock.jsonl',root/f"candidate-{packet['epoch']}.json")},
             scope='Fixed ES10 grasp and controlled signal; voluntary successor. No in-flight motion revision established.'))
    return rows


if __name__=='__main__':
    import sys
    cases=None
    if sys.argv[2:]==['fast']:
        from rua_r05.signal_trial import FAST_CASES
        cases=FAST_CASES
    elif sys.argv[2:]==['fast-v2']:
        from rua_r05.signal_trial import READY_FAST_CASES
        cases=READY_FAST_CASES
    elif sys.argv[2:]:raise ValueError('optional group: fast or fast-v2')
    print(json.dumps(summarize(sys.argv[1],cases),indent=2))
