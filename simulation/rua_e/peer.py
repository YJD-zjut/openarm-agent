"""E-M05. Reads git-exported evidence without importing the assessed implementation."""
import json
import sys
import hashlib
import re
from pathlib import Path
from collections import Counter


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def audit(root,tag,prior=None):
    p=root/'r03c_data'/tag
    digest=read(p/'files.json')
    events=list(map(json.loads,next(p.glob('?'*32+'.jsonl')).open()))
    receipts={x['call_id']:x['result'] for x in events if x['kind']=='receipt'}
    seen={}
    delta=Counter()
    rows=[]
    for n in sorted(int(f.stem) for f in p.glob('*.response')):
        wire=(p/f'{n}.wire.refs').read_bytes()
        raw=re.sub(rb'@R02PNG([a-f0-9]{64})@',lambda m:(p.parent/(m[1].decode()+'.b64')).read_bytes(),wire)
        assert sha(raw)==digest[f'{n}.wire']
        resp=(p/f'{n}.response').read_bytes()
        assert sha(resp)==digest[f'{n}.response']
        w,v=json.loads(wire),json.loads(resp)
        tools=w.get('tools',[])
        names={t['function']['name'] for t in tools}
        calls=v['choices'][0]['message'].get('tool_calls') or []
        statuses=[]
        for c in calls:
            f=c['function']
            key=(f['name'],json.dumps(json.loads(f['arguments']),sort_keys=True))
            r=receipts.get(c['id'])
            repeated=key in seen
            if repeated:
                delta['repeat']+=1
                if r is None or seen[key] is None:
                    delta['missing_comparison']+=1
                elif r!=seen[key]:
                    delta['different_receipt']+=1
                else:
                    delta['same_receipt']+=1
            seen[key]=r
            statuses.append(dict(name=f['name'],offered=f['name'] in names,repeat=repeated))
        usage=v['usage']
        t=v['timings']
        r=dict(turn=n,tool_count=len(tools),schema=sha(json.dumps(tools,sort_keys=True).encode()),
               gripper='gripper' in names,workspace='workspace' in names,calls=statuses,
               prompt=usage['prompt_tokens'],cache=t['cache_n'],tokens=usage['total_tokens'],
               infer_ms=t['prompt_ms']+t['predicted_ms'])
        if prior:
            assert r==prior['turns'][n-1]
        if tag=='E02' and tools:
            assert f'Tool-capable turn {n} of 20 ({20-n} more after this)' in w['messages'][0]['content']
        rows.append(r)
    if prior:
        assert len(prior['turns'])==len(rows) and prior['identical_call_count']==delta['repeat']
    return dict(turns=len(rows),wire_count=len(list(p.glob('*.wire.refs'))),
                offered_gripper=sum(x['gripper'] for x in rows),repeat_detail=dict(delta),
                tokens=sum(x['tokens'] for x in rows),unoffered=[x for r in rows for x in r['calls'] if not x['offered']])

if __name__=='__main__':
    if not __debug__:
        raise RuntimeError('assertions required')
    root=Path(sys.argv[1])
    legacy=read(root/'r03e_data/legacy.json')
    tags=sys.argv[2:] or list(legacy)
    print(json.dumps({t:audit(root,t,legacy.get(t)) for t in tags},indent=2))
