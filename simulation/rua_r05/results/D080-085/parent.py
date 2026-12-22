"""S004 check at original unanswered turn, not the subsequent task."""
import json,sys
from pathlib import Path
from rua_r05.signal_history import one,check
from rua_r05.placement_windows import placement
p=Path(sys.argv[1])
events=list(map(json.loads,one(p.glob('?'*32+'.jsonl')).open()))
a=next(i for i,e in enumerate(events) if e['kind']=='preflight' and e['turn']==23)
check(not any(e['kind']=='research_followup' for e in events[:a]),'task')
last=[e['state'] for e in events[:a] if e['kind']=='sample'][-1]
rows=list(map(json.loads,(p/'evaluation/a11.jsonl').open()))
start=next(i for i,r in enumerate(rows) if r['terminal'])
end=one(i for i,r in enumerate(rows) if r['terminal'] and r['time']==last['time'])
print(json.dumps(placement(rows[start:end+1],19),indent=2))
