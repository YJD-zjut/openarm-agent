"""FM-R1: isolated counterfactual wire. Never execute the generated response."""
import json,sys
from copy import deepcopy
from pathlib import Path


def compact(w):
    out=deepcopy(w)
    prior={}
    changed=[]
    for i,m in enumerate(out['messages']):
        if m['role']!='tool':continue
        d=json.loads(m['content'])
        if not isinstance(d,dict) or not d.get('attempt_id'):continue
        key=(d['attempt_id'],d['operation_number'])
        if key in prior:
            j,prev=prior[key]
            # Require exact typed field equality; retain status and all risk flags.
            if all(k in prev and json.dumps(prev[k])==json.dumps(v) for k,v in d.items()):
                fields=[k for k in ('body','actual_base','intent','stages') if k in d]
                if not fields:continue
                for k in fields:del d[k]
                d['same_fields_as_tool_call']=[out['messages'][j]['tool_call_id'],fields]
                m['content']=json.dumps(d,ensure_ascii=False)
                changed.append(i)
                continue
        prior[key]=(i,d)
    return out,changed


def expand(out,changed):
    w=deepcopy(out)
    for i in changed:
        d=json.loads(w['messages'][i]['content'])
        ref,fields=d.pop('same_fields_as_tool_call')
        source,=[m for m in w['messages'][:i] if m.get('tool_call_id')==ref]
        prev=json.loads(source['content'])
        d.update({k:prev[k] for k in fields})
        w['messages'][i]['content']=json.dumps(d,ensure_ascii=False)
    return w


def check(w):
    c,ids=compact(w)
    restored=expand(c,ids)
    for i in ids:
        if json.loads(restored['messages'][i]['content'])!=json.loads(w['messages'][i]['content']):
            raise ValueError('not reversible')
        restored['messages'][i]=w['messages'][i]
    if restored!=w or len(ids)!=2:raise ValueError('not matched')
    return c,ids


if __name__=='__main__':
    w=json.loads(Path(sys.argv[1]).read_bytes())
    c,ids=check(w)
    print(ids,len(json.dumps(w)),len(json.dumps(c)))
    if len(sys.argv)==3:
        from rua_perception.physical import infer
        path=Path(sys.argv[2])
        path.mkdir()
        (path/'0.request.json').write_text(json.dumps(c))
        result=infer(c)
        (path/'0.response.json').write_text(json.dumps(result))
        print(result.get('usage'),result.get('error'))
