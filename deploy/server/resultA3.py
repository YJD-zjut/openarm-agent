"""Read-only post-run outcome export. Never imported by the agent."""
import sys,json,hashlib
from pathlib import Path
sys.path.insert(0,str(Path.cwd()/'simulation'))
from index20a2 import audit
for k in sys.argv[1:]:
 a=audit(Path(k+'.audit'));p=Path('simulation/runs')/a['run']
 e=json.loads((p/'events.json').read_text())
 h=json.loads((p/'history.json').read_text())
 a.pop('track',None)
 native=bool(e['requests']) and all(
     json.loads((p/f"{i}.response.json").read_text()).get("model")=="Qwen3.5-4B"
     and "template" in json.loads((p/f"{i}.response.json").read_text())
     for i in range(len(e["requests"])))
 a.update(source='self/Qwen3.5-4B/'+Path('../arm').read_text().strip() if native else 'unverified', split='A3',training_allowed=False,
          fixture_sha=hashlib.sha256((Path('simulation/runs/cross14')/('20'+k[1:])/'states.npy').read_bytes()).hexdigest(),
          terminal=h[-1]['content'] if h[-1]['role']=='assistant' else None,termination=e['termination'],
          requests=len(e['requests']),tokens=sum(q['usage']['total_tokens'] for q in e['requests'] if q['usage']),
          wall_s=e['wall_s'],request_s=sum(q['s'] for q in e['requests']),calls=[(q['tool'],q['schema'],q['result'].get('error')) for q in e['calls']])
 print(json.dumps(a,ensure_ascii=False))
