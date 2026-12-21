import os,json,hashlib
from pathlib import Path
out=Path(os.environ['R04_OUTPUT'])
j=out.parent
p=j/'R04M-RB11B/server'
read=lambda f:json.loads(f.read_bytes())
inputs=list(map(json.loads,(p/'input.jsonl').read_bytes().splitlines()))
ready,*responses=map(json.loads,(p/'output.jsonl').read_bytes().splitlines())
assert ready['ready'] and len(set(x['client_request_id'] for x in inputs))==5
for w,r,(name,i) in zip(inputs,responses,[('04',0),('04',1),('04',2),('06',0),('04',0)],strict=True):
    assert w.pop('client_request_id')==r['client_request_id']
    prev=j/f'R04M-RA{name}G1'
    assert w==read(prev/f'{i}.wire') and not w['tools']
    ref=read(prev/f'{i}.response')
    print(name,i,r['usage'],r['seconds'],r['peak_bytes'],r.get('raw'),ref.get('error'),ref.get('token_ids')==r['token_ids'])
assert responses[0]['token_ids']==responses[2]['token_ids']==responses[4]['token_ids']
