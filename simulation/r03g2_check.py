"""Post-run only. Independent contact times, actual displacement and consumption."""
from r03g_compare import rows,trace,SIDE,events,root
import numpy as np,json
from r03g_live_score import audit

def review(tag):
    assert trace(tag)[:81]==trace('ES10')
    records=rows(tag)
    post=[v for v in records if v['time']>=4.05-1e-9]
    def pos(v):return np.array(v['objects']['19']['xyz'])
    clock=list(map(json.loads,(root/tag/'clock.jsonl').read_bytes().splitlines()))
    samples={x['step']:x['ns'] for x in clock if x['kind']=='sample'}
    inputs={x['step']:x['ns'] for x in clock if x['kind']=='input'}
    log=events(tag)
    assert log[-1]['kind']=='end' and not log[-1]['unknown']
    observed=[]
    for a in log:
        if a['kind']=='g_current':
            p=a['packet']
            assert p['epoch']==a['turn']
            observed.append(dict(ready=p['ready_ns'],consumed=a['ns'],step=a['step'],decision=p['call'] and p['call'][1]))
        if a['kind']=='handoff_checked' and a['ready']:
            assert a['ns']>=samples[a['end']]
        if a['kind']=='resolve_current' and a['tool']=='move':
            observed[-1]['first_command_ns']=inputs[a['step']+1]
            assert inputs[a['step']+1]>observed[-1]['consumed']
    for v in observed:
        n=v['step']
        h=[a['ns'] for a in log if a['kind']=='handoff_checked' and a['end']==n and a['ready'] and a['ns']>=v['ready']]
        v['ready_checked_ns']=min(h,default=None)
        assert v['ready']<=v['consumed']
    return dict(turns=observed,early=[a for a in clock if a['kind']=='yield_hold'],
            displacement_mm=((pos(post[-1])-pos(post[0]))*1000).tolist(),samples=len(post),
            held=sum(not v['objects']['19']['links'] and {SIDE[g] for g,j,ok in v['fingers'] if ok and j==19}=={0,1} for v in post),
            end_step=max(samples),cancelled=any(a['kind']=='cancelled' for a in log))

if __name__=='__main__':
    result={f'G2S{i}':review(f'G2S{i}') for i in range(11,17)}
    assert result['G2S15']['cancelled'] and result['G2S15']['end_step']==93
    assert trace('G2S15')==trace('G2S14')[:93]==trace('G2S16')[:93]
    for k,v in result.items():print(k,v['end_step'],v['displacement_mm'][0],v['samples'],v['held'])
    (root/'G2-duplex.json').write_text(json.dumps(result,indent=2))
