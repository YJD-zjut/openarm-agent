"""Recompute source-preserving comparisons from actual trace and response files."""
import json,hashlib
from pathlib import Path
import numpy as np

def read(p):return [json.loads(x) for x in p.read_text().splitlines()]
out={}
for label in ('b7','b9'):
 p=Path('r02_evidence/S-runtime')/('S04-'+label)
 old=Path('../../R01')/label/'trace.jsonl';a=read(old);b=read(p/'evaluation/trace.jsonl')
 assert len(a)==len(b)
 out[label]=dict(steps=len(b),same_actions=all(x['u']==y['u'] for x,y in zip(a,b)),max_state_delta=max(float(np.max(abs(np.array(x['state'])-y['state']))) for x,y in zip(a,b)),verdict=json.loads((p/'evaluation/extension.json').read_text())['verdict'])
 assert out[label]['same_actions'] and out[label]['max_state_delta']==0
for tag in ('S03-zero','S03-target','S03-target-v2'):
 p=Path('r02_evidence/S03')/tag.removeprefix('S03-') if tag in ('S03-zero','S03-target') else Path('r02_evidence/S-runtime')/tag
 t=read(p/'evaluation/trace.jsonl')
 if tag=='S03-zero':base=t[:47]
 else:assert t[:47]==base
 out[tag]=dict(steps=len(t),last_error_m=float(np.linalg.norm(np.array(read(p/'control/audit.jsonl')[-1]['end46']['eef'])-[.076,-.09,.2])))
for tag in ('S04-autonomous3302','S04-autonomous4102'):
 p=Path('r02_evidence/S03')/tag.removeprefix('S03-') if tag in ('S03-zero','S03-target') else Path('r02_evidence/S-runtime')/tag;events=read(next(p.glob('?'*32+'.jsonl')))
 charges=[x['spent'] for x in events if x['kind']=='charge']
 tokens=sum(json.loads(f.read_bytes())['usage']['total_tokens'] for f in p.glob('*.response'))
 assert charges[-1]==tokens
 out[tag]=dict(tokens=tokens,requests=len(list(p.glob('*.response'))),steps=len(read(p/'evaluation/trace.jsonl')),first=read(p/'control/audit.jsonl')[-1]['receipt']['first'])
print(json.dumps(out,indent=2))
