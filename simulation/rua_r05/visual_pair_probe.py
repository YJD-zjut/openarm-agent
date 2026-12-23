"""Offline first-view versus repeated-view decision, never execute proposals."""
from hashlib import sha256
from pathlib import Path
import json, sys
from rua_r05.endpoint_probe import check,one,run
from r01_v2_count import count
from r04b_window import room

def build(root):
    ledger=list(map(json.loads,one(root.glob('?'*32+'.jsonl')).open()))
    check(ledger[-1]['kind']=='end','unfinished')
    def source(n):
        blob=(root/f'{n}.wire').read_bytes()
        check(sha256(blob).hexdigest()==one(e['wire'] for e in ledger if e['kind']=='preflight' and e['turn']==n),'source')
        w=json.loads(blob)
        check(w['model']=='qwen4' and w['reasoning_effort']=='low','model')
        c=one(m['content'] for m in w['messages'] if isinstance(m['content'],list))
        check(c[1]['text']=='agentview' and c[2]['type']=='image_url','view')
        return w,c
    _,pre=source(30)
    first=json.loads(pre[0]['text'])['snapshot']
    check(first['state_id']==one(e['state_id'] for e in ledger if e['kind']=='research_followup'),'handoff')
    rows=[]
    for n,order in ((64,('repeat','first')),(65,('first','repeat'))):
        for mode in order:
            w,now=source(n)
            snap=json.loads(now[0]['text'])['snapshot']
            check(snap['snapshot_id']=='ff63993097394749adca7e2c2403d717' and pre[2]!=now[2],'pair')
            label='Current capture repeated' if mode=='repeat' else 'Historical capture at start of active goal'
            now.extend([dict(type='text',text=label+' (agentview).'),(now if mode=='repeat' else pre)[2]])
            limit=w['max_tokens']=4096
            tokens=count(w,output_limit=limit,adaptive=True,engine_window=True)
            check(room(tokens)>=limit,'context')
            raw=json.dumps(w).encode()
            rows.append((dict(tag=f'R05D{123+len(rows)}',turn=n,mode=mode,prompt=tokens,limit=limit,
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
