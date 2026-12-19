"""Independent timing preconditions. No calls, no physics."""
from pathlib import Path
import json,hashlib
if not __debug__:raise RuntimeError('enable assertions')
def read(tag,name):
    d=Path('r03c_data')/tag
    b=(d/name).read_bytes()
    assert hashlib.sha256(b).hexdigest()==json.loads((d/'files.json').read_bytes())[name]
    return list(map(json.loads,b.splitlines()))
a='control/audit.jsonl'
p='evaluation/trace.jsonl'
previous=read('FS46',a)
target=previous[-1]['cmd']['xyz']
for tag,row in [('FS46',previous[-2]),('ES10',read('ES10',a)[-1])]:
    start=row['end46']['eef']
    print(tag,row['end'],start,'->',target,'delta mm',[1000*(x-y) for x,y in zip(target,start)])
baseline=read('FS46',p)
series={}
for tag in ('FS51','FS52','FS53','FS54'):
    path=next((Path('r03c_data')/tag).glob('?'*32+'.jsonl'))
    log=read(tag,path.name)
    tr=series[tag]=read(tag,p)
    assert tr[:98]==baseline[:98]
    cmd=read(tag,a)
    times=[e['step'] for e in log if e['kind']=='consume_candidate']
    status,=[e['status'] for e in log if e['kind']=='transfer_outcome']
    assert tr[-1]['step']==cmd[-1]['end']
    if times:
        assert len(times)==1 and cmd[-1]['cmd']==previous[-1]['cmd'] and times[0]==cmd[-1]['start']
    else:assert all(x['cmd'].get('hold_steps')==12 for x in cmd if x['start']>=98)
    print(tag,status,times,'TCP dx mm',1000*(cmd[-1]['end46']['eef'][0]-previous[-2]['end46']['eef'][0]))
assert series['FS51']==baseline and series['FS52'][:110]==series['FS53'][:110]
assert series['FS53']==series['FS54']
