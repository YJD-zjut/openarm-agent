"""Replay archived professional outputs into a private tool directory, no inference."""
import json, os
from pathlib import Path
from hashlib import sha256
from types import SimpleNamespace
import numpy as np
from jsonschema import Draft202012Validator
from .local_regions import LocalRegions,source
from .probability_regions import ProbabilityRegions
from .schema_exposure import main as schema

out=Path(os.environ['R04_OUTPUT'])
base=out.parent/'M05-R06PROF3'
report=json.loads((base/'result.json').read_bytes())
run=report['run']
original=Path('runs')/run
reference=report['rows'][0]['source']['reference']
log=list(map(json.loads,(original/'stream.jsonl').read_bytes().splitlines()))
sim=SimpleNamespace(run=out/run,stream_dir=original/'stream',
    subscriptions={reference:SimpleNamespace(log=log)},ops=[],snap=None,d=SimpleNamespace(time=report['rows'][-1]['source']['sim_s']))
sim.run.mkdir()
driver=LocalRegions(semantic_port=19156)
entries=[]
for row in report['rows']:
    cam=row['camera']
    address=dict(source_kind='recorded_view',reference=reference,camera=cam,revision=row['source']['views'][cam]['revision'])
    obs,_=source(sim,**address)
    f=base/row['file']
    assert sha256(f.read_bytes()).hexdigest()==row['output_sha256']
    with np.load(f,allow_pickle=False) as saved:
        regions=ProbabilityRegions(obs,saved['probability'],row['description'],row['result']['backend'])
    assert regions.page()==row['result']
    driver._store(sim,regions,address,row['start_ns'],row['end_ns'])
    entries.append((regions,address,row))

reg,addr,r=entries[0]
again=ProbabilityRegions(reg.obs,reg.probability,reg.description,dict(reg.metadata,inference_s=1.23))
try:driver._store(sim,again,addr,r['start_ns'],r['end_ns'])
except ValueError as exc:
    print('same source, probability and model, synthetic elapsed-only change:',exc,flush=True)
    raise
journal=list(map(json.loads,(sim.run/'local-semantic-regions/queries.jsonl').read_bytes().splitlines()))
assert len(journal)==22 and journal[0]['query_id']==journal[-1]['query_id']
assert journal[0]['backend']!=journal[-1]['backend']
bad=ProbabilityRegions(reg.obs,reg.probability,reg.description,dict(reg.metadata,weights_sha256='foreign'))
try:driver._store(sim,bad,addr,r['start_ns'],r['end_ns'])
except ValueError:pass
else:raise AssertionError('wrong model accepted')
schema()
name='compare_visible_regions'
spec,=[s['function'] for s in driver.tools_for(sim,driver.setup()[1]) if s['function']['name']==name]
assert name not in driver.writes
def call(a,b,x,y):
    args=dict(first_query_id=a,second_query_id=b,first_region_id=x,second_region_id=y)
    Draft202012Validator(spec['parameters']).validate(args)
    result=driver.call(sim,name,args,[])
    assert result['executed'] is False and result['action_authorization'] is None
    return result

rows=json.loads((out.parent/'M01-R06SURFACE2/visible.json').read_bytes())
cases=[]
for row in rows:
    for pair in row['pairs']:
        x,y=pair['first']['region'],pair['second']['region']
        a,b=x.split(':')[0],y.split(':')[0]
        result=call(a,b,x,y)
        assert result['comparison']==pair
        cases.append([x,y])
x,y=cases[0]
a,b=x.split(':')[0],y.split(':')[0]
empty=next(k.identity for k,_,_ in entries if k.count==0)
errors=[]
for args in [(b,a,y,x),(a,a,x,x),(a,b,y,x),(empty,b,empty+':1',y),('0'*64,b,x,y)]:
    errors.append(call(*args)['error'])
assert errors[-1]=='unknown query ID' and all('/' not in e for e in errors)
assert len(cases)==57 and len(journal)==22
print(len(cases),errors)
(out/'summary.json').write_text(json.dumps(dict(matches=len(cases),errors=errors,source_count=len(entries))))
