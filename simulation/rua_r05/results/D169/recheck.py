"""Read-only SHA and actual call/reply pairing. No inference or motion."""
import json,sys,hashlib
from pathlib import Path
inv=json.loads((Path(__file__).parents[1]/'S001-inventory.json').read_text())
root=Path(sys.argv[1])/inv['raw_run']
manifest={r['path']:r['sha256'] for r in inv['files']}
def read(name):
    b=(root/name).read_bytes()
    assert hashlib.sha256(b).hexdigest()==manifest[name]
    return json.loads(b)
rows={}
for i in (15,16,17,18,19,20,21,22,23):
    batch=[]
    for call in read(f'{i}.response')['choices'][0]['message']['tool_calls']:
        fn=call['function']
        msgs=read(f'{i+1}.wire')['messages']
        receipt,=[json.loads(x['content']) for x in msgs if x.get('tool_call_id')==call['id']]
        batch.append(dict(tool=fn['name'],args=json.loads(fn['arguments']),id=call['id'],
           feedback={k:receipt[k] for k in ['status','reason','ref','actual_steps','execution','target_minus_actual_world_m'] if k in receipt}))
    rows[i]=batch[0] if len(batch)==1 else batch
for old,new in [(15,16),(20,22)]:
    a,b,c=rows[old],rows[new],rows[new+1]
    assert a['tool']==b['tool']=='preview_move' and c['tool']=='execute_plan'
    assert a['feedback']==dict(status='not_started',reason='invalid_contract')
    assert not {'orientation','yaw_world_rad'}&a['args'].keys() and 'orientation' in b['args']
    assert b['feedback']['status']=='read' and b['feedback']['ref']==c['args']['ref']
    assert c['feedback']['status']=='partial' and c['feedback']['reason']=='endpoint_residual'
assert rows[15]['args']=={k:v for k,v in rows[16]['args'].items() if k!='orientation'}
assert rows[20]['args']['xyz_m']!=rows[22]['args']['xyz_m']
print(json.dumps(rows,indent=2))
