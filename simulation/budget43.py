"""Post-hoc only; classify controls issued, not physical effects."""
from pathlib import Path as P
import json,sys,itertools
for r in {r['trace_sha']:r for r in map(json.loads,open(sys.argv[1])) if r.get('trace_sha') and any(c[1]=='step_budget' for c in r.get('tools',[]))}.values():
 d=P('../../..')/r['path']
 c=next(c for c in json.load(open(d/'events.json'))['calls'] if c['result'].get('reason')=='step_budget')
 a=c['result']['before']['steps']
 t=list(map(json.loads,(d/'evaluation/trace.jsonl').read_text().splitlines()))[a:]
 cmd=[(g,len(list(j))) for g,j in itertools.groupby(t,lambda v:v['u'][-1])]
 phase='grasp'
 if c['tool']=='place_on_support':
    release=next((i for i,v in enumerate(t) if v['u'][-1]==-1),len(t))
    n=len(t)-release
    phase='no_open_cmd' if not n else 'opening_partial' if n<12 else 'opening_end' if n==12 else 'post_open'
 print(json.dumps(dict(run=d.name,trace_sha=r['trace_sha'],refs=r['refs'],tool=c['tool'],start=a,total=r['steps'],command_runs=cmd,phase=phase,official=r['official_last'])))
