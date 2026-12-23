"""Offline fixed-prefix delivery, no model or simulator."""
import json,hashlib
from pathlib import Path
p=Path(__file__).parent
e=list(map(json.loads,(p/'ledger-prefix.jsonl').read_bytes().splitlines()))
z=e[-1]
assert z['kind']=='preflight' and z['turn']==89
blob=(p/'89.wire').read_bytes()
assert hashlib.sha256(blob).hexdigest()==z['wire']
start=next(i for i,x in enumerate(e) if x['kind']=='research_followup')
goal=e[start]['id']
sources={x['result']['execution']:x['result'] for x in e[start:] if
 x['kind']=='receipt' and x['result'].get('physical_feedback') and x['result'].get('execution')}
w=json.loads(blob)
mark='Historical execution boundaries for this goal only. TCP/contact samples, not object identity, current state or task verdict. '
shown,_=json.JSONDecoder().raw_decode(w['messages'][2]['content'].split(mark,1)[1])
assert {x['execution'] for x in shown}==set(sources)
for r in shown:
 src=sources[r['execution']]
 assert r['status']==src['status']
 b=r['historical_boundary_only'];s=src['body']
 assert b['sim_s']==s['time'] and b['eef_world_m']==s['eef']
 assert b['contact_checks']==s['contact_checks']
last=[x for x in e if x['kind']=='task_boundary_projection'][-1]
assert last['selected'] and last['goal']==goal
print(json.dumps(dict(turn=89,goal=goal,executions=list(sources),projection=last),indent=2))
