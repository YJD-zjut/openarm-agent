"""Read only: do not convert independent samples into a verified execution."""
from pathlib import Path
from rua_r05.signal_history import check,one
from rua_r05.completed_run import collect
import json,sys
p=Path(sys.argv[1])
es=list(map(json.loads,one(p.glob('?'*32+'.jsonl')).open()))
c=list(map(json.loads,(p/'control/audit.jsonl').open()))[-1]
key=c['receipt']['execution']
samples=[v for v in map(json.loads,(p/'evaluation/a11.jsonl').open()) if v['key'][0]==key]
check(c['receipt']['status']=='unknown' and es[-1]['unknown'] and es[-1]['locked'],'isolation')
stop=one(e for e in es if e['kind']=='receipt' and e['result'].get('execution')==key)
check(not any(e['kind']=='dispatch' for e in es[es.index(stop):]),'replay')
def wire(n):return json.loads((p/f'{n}.wire').read_bytes())
def call(n):
    return one(json.loads((p/f'{n}.response').read_bytes())['choices'][0]['message']['tool_calls'])
def delivered(n):
    v=one(json.loads(m['content']) for m in wire(n+1)['messages']
          if m.get('tool_call_id')==call(n)['id'])
    return v
check(call(30)['id']==stop['call_id'],'unknown command')
first=next(r for r in samples if 1 in r['objects']['19']['links'])
check(first['index']==c['receipt']['first']['sample'],'contact sample')
review=collect(p)
print(json.dumps(dict(last=c['receipt'],cause=c['error'],controller=c['action'],cmd=c['cmd'],
    before=delivered(27),decision=call(30),available=one(t['function'] for t in wire(30)['tools']
        if t['function']['name']=='lower_until_support'),delivered_unknown=delivered(30),
    missing=[k for k in ('dispatch','boundary','experience','effect')
             if not any(e['kind']==k and e.get('execution')==key for e in es)],
    contact=[dict(sample=r['index'],time=r['time'],clearance_m=r['objects']['19']['clearance'],
                   links=r['objects']['19']['links'],fingers=r['fingers'])
             for r in (samples[0],first,samples[-1])],
    status={k:(v['status'],v.get('error')) for k,v in review['checks'].items()},
    resources=review['root_usage'],delegated=review['delegated_responses'],
    answers=review['terminal_model_messages']),indent=2))
