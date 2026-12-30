"""Resolve a historical lookup against the frozen prefix, without a live session."""
from pathlib import Path
import json
from rua_r07cm.gallery import step_range
from r04_event import tap

base=Path('rua_r07c/results')
h=json.loads((base/'R07S209/history.json').read_text())
root=Path('runs')/h['run']
for n,t in enumerate([22,22,24,24,26,26],221):
    response=json.loads((base/f'H221-226/{n}.response').read_text())
    tool,=response['choices'][0]['message']['tool_calls']
    f=tool['function']
    if f['name']!='sensor_history':
        print(n,f['name'],'no historical lookup')
        continue
    a=json.loads(f['arguments'])
    available=[int(k) for k,s in h['sources'].items() if t in s['gallery']]
    keys=[a['step']] if set(a)=={'step'} else step_range(dict({'overview':'agentview'},**a),available)
    for k in keys:
        assert k in available
        src=h['sources'][str(k)]
        packet=tap(root/f'r05-frame-{k}.npz',h['run'],received_ns=src['published'])
        assert packet['step']==k and packet['evidence']==src['evidence']
        print(n,a,k,src['rgb'],src['depth_compatible'],packet['evidence'])
