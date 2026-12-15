import json,sys
from pathlib import Path
for line in open(sys.argv[1]):
    if not line.startswith('MROW '):continue
    v=json.loads(line[5:])
    p=Path('runs')/v['run']
    e=json.loads((p/'events.json').read_text())
    out=dict(mode=v['mode'],key=v['key'],steps=v['steps'],official=v['official'],
             steps_by_motion=[(a['tool'],a['steps'],a.get('eligible_lift',a.get('placed')),a['reason']) for a in v['actions']],
             new_tokens=[(q['usage'] or {}).get('completion_tokens') for q in e['requests']],
             last_content=(json.loads((p/'history.json').read_text())[-1].get('content') or '')[:100])
    print(json.dumps(out,ensure_ascii=False))
