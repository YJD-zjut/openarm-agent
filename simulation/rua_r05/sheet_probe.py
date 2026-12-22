"""Counterfactual input only. No generation, replay or evaluator."""
import json
from pathlib import Path
from hashlib import sha256
from types import SimpleNamespace
from rua_r05.point_sheet import expand
from rua_r05.retention import observations
from r01_v2_count import count


def probe(root):
    root=Path(root)
    def load(n):return json.loads((root/f'{n}.wire').read_bytes())
    views=load(138)['messages']
    capture=next(m for m in views if m['role']=='user' and isinstance(m['content'],list))
    sid,state=next(iter(observations(dict(messages=[capture]))))
    ledger,=root.glob('?'*32+'.jsonl')
    refs=[r for r in map(json.loads,ledger.open()) if r['kind']=='references']
    index=int(load(139)['messages'][2]['content'].rsplit(' ',1)[1])+1
    assert any(r['views'][-1]==index for r in refs)
    history=[dict(role='unavailable') for _ in range(index)]+[capture]
    for n in range(139,149):
        w=load(n)
        assert observations(w)=={(sid,state)}
        messages=w['messages']
        start=next(i for i,m in enumerate(messages) if m['role']=='assistant')
        prior=json.loads((root/f'{n-1}.response').read_bytes())['choices'][0]['message']
        assert messages[start]['tool_calls']==prior['tool_calls']
        last_tool=max(i for i,m in enumerate(history) if m['role']=='tool') if n>139 else index-1
        assert last_tool==int(messages[2]['content'].rsplit(' ',1)[1])
        assert messages[-1]['role']=='user' and messages[-1]['content']==load(139)['messages'][-1]['content']
        history.extend(messages[start:-1])
    events=[]
    s=SimpleNamespace(readonly=False,unknown=False,snapshot=dict(snapshot_id=sid,state_id=state),
                      event=lambda kind,**kw:events.append(kw))
    out=expand(s,w,history)
    assert out is not w and w['messages'][3:]==out['messages'][3:]
    assert not set(k for k in w if w[k]!=out[k])-{'messages','max_tokens'}
    sheet=json.loads(out['messages'][2]['content'].splitlines()[-1])
    assert len(sheet['rows'])==24
    n=count(dict(w,max_tokens=4096))
    assert n==json.loads((root/'148.response').read_bytes())['usage']['prompt_tokens']
    return dict(run=root.name,turn=148,prior_prompt=n,projection=events,
                sheet=sheet,output_room=out['max_tokens'],generation=False,
                original_wire_sha256=sha256((root/'148.wire').read_bytes()).hexdigest())


if __name__=='__main__':
    import sys
    print(json.dumps(probe(sys.argv[1]),indent=2))
