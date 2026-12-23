"""Read-only current-task receipt exposure, no policy code or simulator."""
import json,sys
from pathlib import Path
from hashlib import sha256
root=Path(sys.argv[1])
ledger,=root.glob('?'*32+'.jsonl')
events=list(map(json.loads,ledger.read_bytes().splitlines()))
records={}
goal=None
out=[]
projection=None
for e in events:
    if e['kind'] in ('current_user_task','research_followup'):
        records={}
        goal=e['id']
    if e['kind']=='receipt' and e['result'].get('physical_feedback'):
        r=e['result']
        if r.get('execution'):records[r['execution']]=r
    if e['kind']=='task_boundary_projection': projection=e
    if e['kind']!='preflight':continue
    raw=(root/f"{e['turn']}.wire").read_bytes()
    assert sha256(raw).hexdigest()==e['wire']
    w=json.loads(raw)
    text=w['messages'][2]['content']
    if not isinstance(text,str):continue
    mark='Historical execution boundaries for this goal only. TCP/contact samples, not object identity, current state or task verdict. '
    if mark not in text:continue
    refs,_=json.JSONDecoder().raw_decode(text.split(mark,1)[1])
    assert len({r['execution'] for r in refs})==len(refs)
    assert projection['selected'] and projection['goal']==goal
    for r in refs:
        src=records[r['execution']]
        assert r['status']==src['status']
        p=r['historical_boundary_only'];b=src['body']
        assert p['stop']==src['physical_feedback']['stop']
        if 'step' in p:
            assert p['step']==b['steps'] and p['sim_s']==b['time']
            assert p['eef_world_m']==b['eef'] and p['contact_checks']==b['contact_checks']
    out.append(dict(turn=e['turn'],goal=goal,executions=[r['execution'] for r in refs]))
print(json.dumps(out,indent=2))
