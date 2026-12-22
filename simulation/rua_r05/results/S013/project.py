"""Offline interface diagnostic: only archived model-visible receipts and actual template."""
import json,sys
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace
from rua_r05.motion_history import expand
from r01_v2_count import count

root=Path(sys.argv[1])
events=list(map(json.loads,next(root.glob('?'*32+'.jsonl')).read_bytes().splitlines()))
pre={r['turn']:r for r in events if r['kind']=='preflight'}
def read(i):
    raw=(root/f'{i}.wire').read_bytes()
    assert sha256(raw).hexdigest()==pre[i]['wire']
    return json.loads(raw)
history=[m for n in (63,64) for m in read(n)['messages'] if m['role']=='tool']
logs=[]
end=json.loads(history[-1]['content'])
assert end['body']['id']==end['execution'].split('/')[0]+str(end['operation_number'])
log=SimpleNamespace(id=end['execution'].split('/')[0],op=end['operation_number'])
s=SimpleNamespace(log=log,unknown=False,readonly=False,diagnostic=False,event=lambda kind,**d:logs.append(d))
rows=[]
for n in (64,65,66,70,71):
    w=read(n)
    new=expand(s,w,history)
    measured=count(new,output_limit=new['max_tokens'],adaptive=True,engine_window=True)
    assert measured+new['max_tokens']==32760
    assert w['tools']==new['tools'] and w['messages'][3:]==new['messages'][3:]
    diff=new['messages'][2]['content'].splitlines()
    rows.append(dict(turn=n,wire=pre[n]['wire'],old=32760-w['max_tokens'],projected=measured,
                     pair=json.loads(diff[1]) if new is not w else None))
print(json.dumps(dict(rows=rows,selection=logs),indent=2))
