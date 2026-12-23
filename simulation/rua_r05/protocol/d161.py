"""Frozen one-decision probe. Never dispatch any generated action."""
import json, sys, urllib.request
from types import SimpleNamespace
from pathlib import Path
from hashlib import sha256
from r01_v2_count import count
from r01_v2_agent import send_http
from rua_r05.paged_evidence import expand
from rua_r05.endpoint_probe import run,one,check

def build(root):
    ledger=list(map(json.loads,one(root.glob('?'*32+'.jsonl')).read_bytes().splitlines()))
    check(ledger[-1]['kind']=='end','unfinished')
    follow=one(r for r in ledger if r['kind']=='research_followup')
    history=[]
    rows=[]
    s=SimpleNamespace(event=lambda *a,**k:None)
    for turn in range(1,57):
        raw=(root/f'{turn}.wire').read_bytes()
        pre=one(x for x in ledger if x['kind']=='preflight' and x['turn']==turn)
        check(pre['wire']==sha256(raw).hexdigest(),'original hash')
        ms=json.loads(raw)['messages']
        if turn==follow['after_turn']+1:
            s.goal_history_start=len(history)
            s.active_task=follow['task']
            s.active_task_event=follow['id']
        history.extend(ms[0 if turn==1 else max(j for j,m in enumerate(ms) if m['role']=='assistant'):])
        if turn not in (43,56):
            continue
        w=json.loads(raw)
        check(w['model']=='qwen4' and w['reasoning_effort']=='low' and w['temperature']==0,'model')
        alt=expand(s,w,history)
        check(alt is not w and history[60]['content']==follow['task'],'no handoff')
        note=alt['messages'][2]['content']
        original=w['messages'][2]['content']
        check(note==original+'\nActive goal received at original message index 60. Earlier records predate it.','scope')
        check(dict(alt,messages=[*alt['messages'][:2],w['messages'][2],*alt['messages'][3:]],max_tokens=w['max_tokens'])==w,'other edits')
        variants=[('base',raw),('mark',json.dumps(alt).encode())]
        for mode,data in variants[::1 if turn==43 else -1]:
            payload=json.loads(data)
            limit=payload['max_tokens']
            n=count(payload,output_limit=limit,adaptive=True,engine_window=True)
            check(n+limit+8==32768,'output mismatch')
            rows.append((dict(tag=f't{turn}-{mode}',prompt=n,limit=limit,sha=sha256(data).hexdigest()),data))
    return rows

if __name__=='__main__':
    with urllib.request.urlopen('http://127.0.0.1:11439/v1/models',timeout=5) as f:
        m=one(m for m in json.load(f)['data'] if m['id']=='qwen4')
    check(m['status']['value']=='loaded' and m['meta']['n_ctx']==32768,'service')
    rows=build(Path('runs/82a0586f941b40f5b920596fb03d7b9a'))
    meta=[x for x,_ in rows]
    if len(sys.argv)==1:
        print(json.dumps(meta,indent=2))
    elif sys.argv[1:]==['execute']:
        check(meta==json.loads(Path(__file__).with_name('D161.json').read_bytes()),'input drift')
        run(rows,Path('runs/r05-jobs/D161'),send_http)
    else:
        raise ValueError('unexpected arguments')
