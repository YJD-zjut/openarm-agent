"""Reconstruct actual indices from the last unabridged exchange per wire."""
from hashlib import sha256
import json
from pathlib import Path
import tarfile
from types import SimpleNamespace
from r01_v2_count import count
from rua_r05.paged_evidence import expand

d=Path(__file__).resolve().parents[1]/'S029'
run='82a0586f941b40f5b920596fb03d7b9a'
cases=[]
with tarfile.open(d/'subset.tar.xz') as t:
    def read(name):
        return t.extractfile(run+'/'+name).read()
    ledger=read('00d95bdb6f024658ad7ed95a186dbb1f.jsonl')
    events=list(map(json.loads,ledger.splitlines()))
    follow,=[e for e in events if e['kind']=='research_followup']
    history=[]
    s=SimpleNamespace(event=lambda *a,**kw:None)
    for i in range(1,44):
        raw=read(f'{i}.wire')
        pre,=[e for e in events if e['kind']=='preflight' and e['turn']==i]
        assert sha256(raw).hexdigest()==pre['wire']
        w=json.loads(raw)
        ms=w['messages']
        if i==follow['after_turn']+1:
            s.goal_history_start=len(history)
            s.active_task=follow['task']
            s.active_task_event=follow['id']
        suffix=ms[0 if i==1 else max(j for j,m in enumerate(ms) if m['role']=='assistant'):]
        history.extend(suffix)
        if i not in (22,23,24,43):
            continue
        text=ms[2]['content']
        refs=json.JSONDecoder().raw_decode(text.partition('record. ')[2])[0]
        for ref in refs:
            actual=history[ref['index']]
            if 'execution' in ref:
                assert json.loads(actual['content'])['execution']==ref['execution']
            if 'calls' in ref:
                assert actual['role']=='assistant'
        if i>=23:
            assert history[59]['role']=='assistant' and not history[59].get('tool_calls')
            assert history[60]==dict(role='user',content=follow['task'])
        boundaries=[r['index'] for r in refs if 'historical_boundary_only'in r]
        original=count(dict(w,max_tokens=4096))
        assert original==pre['expected']
        out=expand(s,w,history)
        assert out['tools']==w['tools'] and out['messages'][:2]==ms[:2] and out['messages'][3:]==ms[3:]
        assert out['messages'][2]['content'].startswith(text)
        n=count(dict(out,max_tokens=4096))
        assert n+out['max_tokens']+8==32768
        cases.append(dict(turn=i,wire=pre['wire'],historical_execution_indices=boundaries,
                          history_size=len(history),prompt=original,delta=n-original,
                          added=out['messages'][2]['content'][len(text):]))
print(json.dumps(dict(run=run,ledger_sha256=sha256(ledger).hexdigest(),handoff=follow['id'],
    followup_index=60,cases=cases,model_generations=0,physics_steps=0),indent=2))
