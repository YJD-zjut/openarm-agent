"""Reconstruct the same goal's *prior* legitimate receipts from immutable requests."""
import json,sys
from pathlib import Path
from hashlib import sha256
from rua_r05.endpoint_probe import check,one,run
from rua_r05.paged_evidence import append
from r01_v2_count import count
from r04b_window import room

def build(root):
    events=list(map(json.loads,one(root.glob('?'*32+'.jsonl')).open()))
    start=one(i for i,e in enumerate(events) if e['kind']=='research_followup')
    def source(n):
        raw=(root/f'{n}.wire').read_bytes()
        check(sha256(raw).hexdigest()==one(e['wire'] for e in events if e['kind']=='preflight' and e['turn']==n),'wire')
        return json.loads(raw)
    rows=[]
    for n,order in ((81,('original','boundaries')),(91,('boundaries','original'))):
        w=source(n)
        end=one(i for i,e in enumerate(events) if e['kind']=='preflight' and e['turn']==n)
        history=[]
        for i,e in enumerate(events[start:end],start):
            if e['kind']!='dispatch':continue
            issued=next(t['turn'] for t in reversed(events[start:i]) if t['kind']=='preflight')
            check(issued<n,'time')
            m=one(a for a in source(issued+1)['messages'] if a['role']=='tool' and
                  json.loads(a['content']).get('execution')==e['execution'])
            history.append(m)
        check(len(history)==(10 if n==81 else 11),'earlier dispatches')
        new=append(w,history)
        check(new is not w and new['messages'][:2]==w['messages'][:2] and
              new['messages'][3:]==w['messages'][3:],'scope')
        arms={'original':w,'boundaries':new}
        limit=min(room(count(dict(a,max_tokens=4096))) for a in arms.values())
        for mode in order:
            v=dict(arms[mode],max_tokens=limit)
            check(v['model']=='qwen4' and v['reasoning_effort']=='low','model')
            prompt=count(v,output_limit=limit,adaptive=True,engine_window=True)
            raw=json.dumps(v).encode()
            rows.append((dict(tag=f'R05D{131+len(rows)}',turn=n,mode=mode,prompt=prompt,limit=limit,
                sha=sha256(raw).hexdigest()),raw))
    return rows
if __name__=='__main__':
    rows=build(Path(sys.argv[1]))
    manifest=[r for r,w in rows]
    if len(sys.argv)==2:
        print(json.dumps(manifest,indent=2))
    elif len(sys.argv)==4:
        from r01_v2_agent import send_http
        check(manifest==json.loads(Path(sys.argv[2]).read_bytes()),'manifest')
        run(rows,Path(sys.argv[3]),send_http)
    else:raise ValueError('root [manifest output]')
