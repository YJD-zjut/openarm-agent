"""Reconstruct the proposed goal position on S013, no model calls."""
import sys,json
from pathlib import Path
from hashlib import sha256
from rua_r05.task_context import project_goal
from rua_r05.signal_history import check,one
from rua_r05.endpoint_probe import TURNS
from r01_v2_count import count

root=Path(sys.argv[1])
events=list(map(json.loads,one(root.glob('?'*32+'.jsonl')).open()))
tasks=[e for e in events if e['kind'] in ('current_user_task','research_followup')]
rows=[]
for p in (e for e in events if e['kind']=='preflight'):
    n=p['turn']
    raw=(root/f'{n}.wire').read_bytes()
    check(sha256(raw).hexdigest()==p['wire'],'wire')
    w=json.loads(raw)
    t=tasks[int(n>29)]
    last=w['messages'][-1]
    check(last['role']=='user' and json.loads(last['content'].removeprefix('Current user task event '))==
          dict(event_id=t['id'],task=t['task']),'task id')
    new=project_goal(dict(w,messages=w['messages'][:-1]),t['task'],t['id'])
    check(new['messages'][0]==w['messages'][0] and new['messages'][2:]==w['messages'][2:-1] and
          t['task'] in new['messages'][1]['content'] and new['tools']==w['tools'],'retention')
    if n in (1,29,30,31,64,191,*TURNS):
        measured=count(dict(new,max_tokens=4096))
        rows.append(dict(turn=n,original=32760-w['max_tokens'],projected=measured,
                         last_role=new['messages'][-1]['role'],wire=p['wire']))
print(json.dumps(dict(checked=n,template_samples=rows),indent=2))
