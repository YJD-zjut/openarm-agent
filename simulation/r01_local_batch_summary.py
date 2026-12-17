"""Read raw evidence into separate diagnostic rows; never pools success rates."""
import json
from pathlib import Path
root=Path('../../R01')
records=[]
for name,marker in [('B6','b6-attempt'),('B7','b7-attempt'),('B9','b9-attempt')]:
 p=Path((root/marker).read_text().splitlines()[-1]);responses=list(p.glob('*.response'));tokens=0
 for f in responses:tokens+=json.loads(f.read_text())['usage']['total_tokens']
 trace=[json.loads(l) for l in (p/'evaluation/trace.jsonl').read_text().splitlines()]
 t0=p/'evaluation/t0.json';hold=p/'evaluation/extension.json'
 records.append(dict(id=name,run=p.name,requests=len(responses),tokens=tokens,control_steps=len(trace),target_effect=json.loads(t0.read_text()) if t0.exists() else None,hold=json.loads(hold.read_text())['verdict'] if hold.exists() else None,source='model',classification='development_diagnostic'))
assert records[0]['control_steps']==10 and records[0]['target_effect'] is None
assert all(r['hold']=='short_hold' for r in records[1:])
print(json.dumps(dict(runs=records,pooled_success_rate=None,reason='known development conditions, different interface candidates and scope; independent review pending'),indent=2))
