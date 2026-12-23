"""Matched offline single-generation tests. No real tool dispatch."""
from pathlib import Path
from hashlib import sha256
import json,sys
from rua_r05.endpoint_probe import run,check,one
from rua_r05.dispatch_scope import project
from r01_v2_count import count
from r04b_window import room


def build(root):
    audit=json.loads((Path(__file__).parent/'results/S018/audit.json').read_bytes())
    def read(i):
        path=root/f'{i}.wire'
        data=path.read_bytes()
        check(sha256(data).hexdigest()==audit['input_sha256'][path.name],'binding')
        return json.loads(data)
    d=json.loads(one(m for m in read(26)['messages'] if m['role']=='tool')['content'])
    check(d['receipt']['actual_steps']==22 and d['receipt']['status']=='interrupted','source')
    rows=[]
    for i,mode in enumerate(('base','scope','retained')):
        w=read(28)
        v=w if not i else project(w,d,keep=i==2)
        check(v['messages'][1:]==w['messages'][1:] and v['tools']==w['tools'],'scope')
        check(('historical_dispatch' in v['messages'][0]['content'])==(i==2),'dispatch')
        n=count(dict(v,max_tokens=4096))
        v=dict(v,max_tokens=room(n))
        check(count(v,output_limit=v['max_tokens'],adaptive=True,engine_window=True)==n,'budget')
        if not i:
            check(v==w,'native replay')
        raw=json.dumps(v).encode() if i else (root/'28.wire').read_bytes()
        rows.append((dict(tag=f'R05D{103+i}',mode=mode,prompt=n,limit=v['max_tokens'],
                          sha=sha256(raw).hexdigest()),raw))
    return rows


if __name__=='__main__':
    rows=build(Path(sys.argv[1]))
    meta=[r for r,_ in rows]
    if len(sys.argv)==2:
        print(json.dumps(meta,indent=2))
    else:
        from r01_v2_agent import send_http
        check(json.loads(Path(sys.argv[2]).read_bytes())==meta,'manifest')
        run(rows,Path(sys.argv[3]),send_http)
