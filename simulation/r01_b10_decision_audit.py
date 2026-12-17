"""Extract original visible decision evidence without model re-evaluation."""
import json
from pathlib import Path
p=Path('runs/73cbe6fb78c6478ca2a7b1f362969725')
out=[]
for i in [1,2,3,5]:
 x=json.loads((p/f'{i}.response').read_text());m=x['choices'][0]['message']
 out.append(dict(turn=i,reasoning=m.get('reasoning_content'),tool_calls=m.get('tool_calls'),content=m.get('content')))
print(json.dumps(dict(source='unaltered response fields',turns=out,limitations='reasoning text does not establish hidden internal causal process'),indent=2))
