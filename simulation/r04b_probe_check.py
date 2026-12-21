"""Validate archived intervention scope and actual outcomes, with no inference."""
import json,hashlib
from pathlib import Path
from r04b_read import ORDER,archive,define,room
from r03f_evidence import root

def check():
    d=root/'R04B201'
    files,n,wire,_=archive(d)
    assert n==len(ORDER)
    out=[]
    for i,(tag,mode) in enumerate(ORDER,1):
        src,k,old,_=archive(root/f'R04S{tag}')
        original=old(k)
        base=define(original) if mode in ('defined','both') else original
        m=json.loads((d/f'{i}.json').read_bytes())
        assert files[f'{i}.json']==hashlib.sha256((d/f'{i}.json').read_bytes()).hexdigest()
        u=m['usage']
        cap=room(u['prompt_tokens']) if mode in ('room','both') else original['max_tokens']
        assert wire(i)==dict(base,max_tokens=cap)
        r=json.loads((d/f'{i}.response').read_bytes())
        assert r['usage']==u and (m['source'],m['mode'])==(tag,mode)
        choice=r['choices'][0]
        calls=choice['message'].get('tool_calls') or []
        assert m['finish']==choice['finish_reason'] and m['calls']==[c['function']['name'] for c in calls]
        out.append(dict(m,terminal=not calls and choice['finish_reason']=='stop'))
    return dict(rows=out,total=sum(r['usage']['total_tokens'] for r in out),seconds=sum(r['seconds'] for r in out))
if __name__=='__main__':
    if not __debug__:raise RuntimeError()
    print(json.dumps(check(),indent=1))
