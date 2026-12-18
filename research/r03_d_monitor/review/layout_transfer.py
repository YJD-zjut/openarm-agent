"""Read-only linkage over pinned Git evidence and a hash-checked LIBERO array."""
import json,sys,zipfile,pickletools,gzip,math
from pathlib import Path
import numpy as np
import d_series as ds

ds.REV='5318c066853ab339a848da7181490ac014aed713'
ds.image.cache_clear()


def source(path):
    raw=path.read_bytes()
    assert ds.sha(raw)=='b987f7b11e8f9b47353cd7882e1da38ecdf6ec9715ad8a84346583ea71049fd3'
    import io
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        values=[v.encode('latin1') for op,v,_ in pickletools.genops(z.read('archive/data.pkl'))
                if isinstance(v,str) and len(v)==44000]
    data,=values
    return np.frombuffer(data,dtype='<f8').reshape(50,110)


def inspect(case):
    result=ds.audit(case)
    manifest=json.loads(ds.blob(case+'/files.json'))
    def read(path):
        raw=ds.blob(case+'/'+path)
        assert ds.sha(raw)==manifest[path]
        return raw
    def first(row):
        return {k:x['xyz']+x['quat'] for k,x in row['objects'].items()}
    lines=gzip.decompress(ds.blob(case+'/a11.jsonl.gz')).splitlines()
    result['initial']=first(json.loads(lines[0]))
    result['reset']=first(next(x for x in map(json.loads,lines) if x['terminal']))
    result['source_steps']=[json.loads(x)['last_step'] for x in read('source.jsonl').splitlines()]
    ledger,=[p for p in manifest if len(p)==38 and p.endswith('.jsonl') and '/' not in p]
    receipts={x['result']['execution']:x['result'] for x in map(json.loads,read(ledger).splitlines())
              if x['kind']=='receipt' and 'execution' in x['result']}
    links=[]
    for i in range(1,result['requests']):
        msg=json.loads(read(f'{i}.response'))['choices'][0]['message']
        for call in msg["tool_calls"]:
            name=call['function']['name']
            args=json.loads(call['function']['arguments'])
            wire=json.loads(ds.blob(case+f'/{i+1}.wire.refs'))
            matching=[x for x in wire['messages'] if x.get('tool_call_id')==call['id']]
            item,=matching
            r=json.loads(item['content'])
            r=r.get('receipt',r)
            row=dict(id=call['id'],turn=i,tool=name,status=r.get('status'),ref=args.get('ref'),command=args.get('command'))
            if 'execution' in r:
                ref=receipts[r['execution']]
                assert ref['status']==r['status'] and ref['steps']==r['steps']
                assert r['revision']==ref['revision']
                row.update(execution=r['execution'],steps=r['steps'],reason=r.get('reason'),
                           residual_m=math.dist(r['target_minus_actual_world_m'],[0,0,0])
                           if r.get('target_minus_actual_world_m') is not None else None)
            if name=='workspace':
                output=r['output']['result']
                row.update(nonempty=bool(output),children=[c['tool'] for c in r['components']],
                           child_motion=any(c.get('execution') for c in r['components']))
                if isinstance(output,dict):row['returned_ref']=output.get('ref')
            if name=='preview_move':
                row.update(returned_ref=r['ref'],end=r['prediction']['end'],peak=r['prediction']['peak'])
            if name=='follow_plan' or r.get('status')=='not_started':row.update(reason=r['output'],components=len(r['components']))
            links.append(row)
    assert len(links)==len(result['calls'])
    assert len({r['id'] for r in links})==len(links)
    assert set(receipts)=={r['execution'] for r in links if 'execution' in r}
    result['links']=links
    if case=='D12':result['t0']=json.loads(read('evaluation/t0.json'))
    return result


def run(path):
    states=source(path)
    cases={k:inspect(k) for k in ('D11','D12','D13')}
    offsets={}
    for obj in ('19','21'):
        indices=[j for j in range(states.shape[1]-6)
                 if all(np.allclose(states[i,j:j+7],cases[k]['initial'][obj],atol=1e-12,rtol=0)
                        for i,k in enumerate(('D11','D12')))]
        j,=indices
        poses=states[:,j:j+7]
        offsets[obj]=dict(column=j,span=np.ptp(poses,axis=0).tolist(),
                          distinct_xy_1um=len(np.unique(np.round(poses[:,:2],6),axis=0)),
                          reset_distance_m=math.dist(cases['D11']['reset'][obj][:3],cases['D12']['reset'][obj][:3]))
    return dict(commit=ds.REV,source_rows=len(states),empirical_alignment=offsets,cases=cases)


if __name__=='__main__':
    if not __debug__: raise SystemExit('assertions required')
    print(json.dumps(run(Path(sys.argv[1])),ensure_ascii=False,indent=2))
