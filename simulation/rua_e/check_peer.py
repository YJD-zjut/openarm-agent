"""Incremental physical and decision-boundary audit on Scientist git archive."""
import gzip
import json
import sys
from pathlib import Path
from rua_e.peer import sha,read,audit
from rua_e.tasks import task

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'research/r03_d_monitor/review'))
from reconcile_d import audit as physical

def check(root,tag,prior):
    p=root/'r03c_data'/tag
    r=physical(p)
    # The older helper tracks body19 only. Never give that diagnostic a task score.
    out={k:r[k] for k in ('steps','segments','verified','unavailable','missing')}
    out['requests']=audit(root,tag,prior.get(tag))
    first=None
    with gzip.open(p/'a11.jsonl.gz') as file:
        for x in map(json.loads,file):
            if x['error'] and first is None:
                first=dict(key=x['key'],index=x['index'],error=x['error'],
                    hand_pairs=[a[:6] for a in x['pairs'] if set(a[2:4])&set(range(12,18))])
            if x['terminal'] and x['action']=='reset':
                initial=x['objects']
    out.update(first=first,initial=initial,final=x['objects'])
    if tag in ('E01','E02'):
        assert any(set(a[:2])=={66,95} and set(a[2:4])=={12,21} for a in first['hand_pairs'])
        assert first['index']==([8,2] if tag=='E01' else [14,7])
    cfg=read(p/'config.json')
    if 'r03e_boxes' in cfg:
        key=cfg['r03e_boxes']
        c,_,idx,_=task(key,'hold')
        out['target']=str(19+2*idx)
        for j,(u,v,angle,color) in enumerate(c['objects']):
            obj=initial[str(19+2*j)]
            assert obj['links'] and set(obj['links'])=={1}
            assert abs(obj['xyz'][0]-u)<1e-6 and abs(obj['xyz'][1]-v)<1e-6
            assert abs(obj['xyz'][2]-c['shapes09'][j][1][-1]/2)<.0001
    return out

def proposal(root):
    p=root/'r03c_data/D37'
    d=root/'r03e_data/E03'
    base=read(p/'21.wire.refs')
    assert 'tools' not in base and 'Reporting only' in base['messages'][-1]['content']
    base['messages'].pop()
    hdr=base['messages'][0]
    hdr['content']=hdr['content'].replace('At most 20 responses including final.',
        'One more response is available. You may use tools or finish.')
    base['tools']=read(p/'20.wire.refs')['tools']
    import re
    wire=re.sub(rb'@R02PNG([a-f0-9]{64})@',lambda m:(p.parent/(m[1].decode()+'.b64')).read_bytes(),
                json.dumps(base).encode())
    assert sha(wire)==read(d/'input.json')['sha256']
    resp=(d/'1.response').read_bytes()
    r=read(d/'result.json')
    v=json.loads(resp)
    assert r['response']==sha(resp) and r['tokens']==v['usage']['total_tokens']
    assert r['requested']==[c['function']['name'] for c in v['choices'][0]['message']['tool_calls']]
    return dict(input_sha=sha(wire),response_sha=sha(resp),tokens=r['tokens'],requested=r['requested'])

if __name__=='__main__':
    if not __debug__:
        raise RuntimeError('assertions required')
    root=Path(sys.argv[1])
    prior=read(root/'r03e_data/turns.json')
    results={t:check(root,t,prior) for t in sys.argv[2:]}
    results['E03']=proposal(root)
    print(json.dumps(results,indent=2))
