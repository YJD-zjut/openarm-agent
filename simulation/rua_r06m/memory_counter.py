"""Synthetic wire controls with real Scientist seed journal. No live state."""
from .contrast14 import SRC,OUT
from .memory_snapshot import reconcile
import json,sys
from hashlib import sha256

parent=SRC/'2dbccfce'
for name,h in [('memory_delivery','019b307c66570fe25bf8311ba78cb2f0b47b9b18e6eca1e107ef72da6b3ac14e'),
               ('assets','801c35bb38023b74d74b08f6f43e70a03de860a955de0097bb3bf266358d8ce8'),
               ('memory','eec91ddc568c9de5fcb0d74b7f51dd7e36a77b78d6ce8a7dc8e1084919fa5dc3')]:
    assert sha256((parent/'rua_r05'/(name+'.py')).read_bytes()).hexdigest()==h
sys.path.insert(0,str(parent))
from rua_r05.memory_delivery import audit
from rua_r05.memory import Memory
job=OUT.parent/'I01-R06HACCESS23'
raw=(job/'journal.jsonl').read_bytes()
snapshot=list(map(json.loads,raw.splitlines()))
schema=json.loads((job/'result.json').read_bytes())
tool=next(v for v in schema.values() if isinstance(v,dict) and v.get('name')=='query_memory')
wire=dict(tools=[dict(type='function',function=tool)],messages=[])
report={'journal':sha256(raw).hexdigest(),'synthetic':True,'cases':{}}
for name in ('original','empty','omitted','duplicate','content','promotion','backwards','condition'):
    args=dict(text='box' if name=='empty' else 'release',conditions=dict(drive_steps=15))
    call=dict(id='synthetic',type='function',function=dict(name='query_memory',arguments=json.dumps(args)))
    mem=Memory(job/'journal.jsonl').query(**args)
    hits=mem['results']
    if name=='omitted':hits.pop()
    if name=='duplicate':hits[1]=hits[0]
    if name=='content':hits[0]['record']['value']['content']='altered'
    if name=='promotion':hits[0]['learning_eligibility']='approved'
    if name=='condition':hits[0]['condition_comparison']['drive_steps']='unknown'
    model=dict(role='assistant',tool_calls=[call])
    messages=[model,dict(role='tool',tool_call_id=call['id'],content=json.dumps(dict(status='read',memory=mem)))]
    if name=='backwards':messages.reverse()
    following=dict(messages=messages)
    path=OUT/name
    path.mkdir()
    for f,v in [('1.wire',wire),('1.response',dict(choices=[dict(message=model)])),('2.wire',following)]:
        (path/f).write_text(json.dumps(v))
    try: logged=audit(path,1)['delivered']==1
    except ValueError: logged=False
    try: verified=reconcile(snapshot,wire,call,following)
    except ValueError as e: verified=str(e)
    print(name,logged,verified,flush=True)
    report['cases'][name]=dict(delivery_logged=logged,independent=verified)
    assert isinstance(verified,dict)==(name in ('original','empty'))
assert (job/'journal.jsonl').read_bytes()==raw
(OUT/'result.json').write_text(json.dumps(report,indent=2))
