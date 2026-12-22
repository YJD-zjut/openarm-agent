"""Offline readout of pre-registered D008–013 conditional successor trials."""
from pathlib import Path
from hashlib import sha256
import json
from r04b_tasks_score import motion


def summarize(base):
    base=Path(base);rows=[]
    modes=[('cue','live'),('cue','serial'),('other','serial'),('other','live'),('same','live'),('same','serial')]
    for n,(condition,mode) in zip(range(8,14),modes):
        tag=f'R05D{n:03}'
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
        last_before=max((c['step'] for c in samples if c['ns']<=result['ready_ns']),default=None)
        response_files=sorted(root.glob('*.response'))
        cost=[json.loads(p.read_bytes())['usage'] for p in response_files]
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
             ready_ns=result['ready_ns'],prefix_end_ns=prefix,
             ready_minus_prefix_end_s=(result['ready_ns']-prefix)/1e9,
             consumed_minus_ready_s=(consume['ns']-result['ready_ns'])/1e9,
             last_physical_sample_before_ready=last_before,consumed_step=consume['step'],
             object_delta_after_handoff_m=transfer,physical=final,root_tokens=sum(c['total_tokens'] for c in cost),
             source_wire=packet['wire'],
             outcome=[e for e in es if e['kind']in('watch_outcome','watch_withdrawn')],
             sha256={p.name:sha256(p.read_bytes()).hexdigest()for p in (ledger,root/'clock.jsonl',root/'candidate-2.json')},
             scope='Fixed ES10 grasp and controlled signal; voluntary successor. No in-flight motion revision established.'))
    return rows


if __name__=='__main__':
    import sys
    print(json.dumps(summarize(sys.argv[1]),indent=2))
