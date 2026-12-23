"""Reconcile A16 model-visible displacements, including its terminal input."""
import hashlib
import json
import os
from pathlib import Path
import sys

root=Path(sys.argv[1])
assert root.name=='4c51a835d1ab49c98b7a7f71f49f4da4'
calls=json.loads((root/'events.json').read_bytes())['calls']
rows=[]
for c in calls:
    if c['tool'] not in ('check_motion','execute_robot_action'):
        continue
    n=c['i']+1
    raw=(root/f'{n}.request.json').read_bytes()
    w=json.loads(raw)
    msg=w['messages'][-1]
    assert msg['role']=='tool' and msg['tool_call_id']==c['id']
    assert any(t['function']['name']=='express_translation' for t in w['tools'])
    r=json.loads(msg['content'])
    assert r==c['result']
    if c['tool']=='check_motion':
        if r.get('feasible'):
            assert r['executed'] is False
            key='nominal_base'
        else:
            assert r=={'error':'ik_unreachable'}
            key=None
    else:
        assert r['status']=='completed'
        key='measured_base'
    rows.append(dict(input_turn=n,call=c['id'],field=key,delta=r.get(key),
                     input_sha256=hashlib.sha256(raw).hexdigest()))
assert len(rows)==101 and rows[-1]['input_turn']==117
assert sum(x['field'] is None for x in rows)==91
out=dict(rows=rows,translation_tool_offered=len(rows),
         translation_calls=sum(c['tool']=='express_translation' for c in calls),
         scope='Delivered inputs only. Turn 117 server completed but response not delivered. No comprehension claim.')
Path(os.environ['R04_OUTPUT'],'audit.json').write_text(json.dumps(out,indent=2))
print('translation calls',out['translation_calls'])
