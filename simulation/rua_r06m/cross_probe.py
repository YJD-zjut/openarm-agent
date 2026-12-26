"""Replay archived professional outputs into a private tool directory, no inference."""
import json, os
from pathlib import Path
from hashlib import sha256
from types import SimpleNamespace
import numpy as np
from jsonschema import Draft202012Validator
from .local_regions import source
from .cross_view import CrossView
from .probability_regions import ProbabilityRegions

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
driver=CrossView(semantic_port=19156)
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

name='project_region_to_view'
schema,=[t['function']['parameters'] for t in driver.tools_for(sim,driver.setup()[1]) if t['function']['name']==name]
assert name not in driver.writes
def call(args):
    Draft202012Validator(schema).validate(args)
    reply=driver.call(sim,name,args,[])
    assert not reply['executed'] and not reply['dispatched'] and reply['action_authorization'] is None
    return reply

records=[]
for regions,address,row in entries:
    camera='d435' if row['camera']=='d415' else 'd415'
    paired,=[e for e in log if e['camera']==camera and e['state_id']==regions.obs.identity.state_id]
    present=camera in row['source']['views']
    if present:
        assert paired['revision']==row['source']['views'][camera]['revision']
    dest=dict(address,camera=camera,revision=paired['revision'])
    for item in row['result']['regions']:
        args=dict(dest,query_id=regions.identity,region_id=item['region_id'])
        if not present:
            # Rebuild only the observed revision prefix, never substitute another frame.
            high=max(v['revision'] for v in row['source']['views'].values())
            assert high<paired['revision']
            sim.subscriptions[reference].log=log[:high]
            try:
                early=call(args)
                assert early['error']=='unknown_reference_or_revision' and 'coverage' not in early
            finally:
                sim.subscriptions[reference].log=log
        reply=call(args)
        reply['destination_in_original_bundle']=present
        reply['camera_capture_separation_ms']=abs(paired['captured_ns']-row['source']['views'][row['camera']]['captured_ns'])/1e6
        assert 'coverage' in reply,reply
        c=reply['coverage']
        assert c['inside']+c['outside']+c['behind']==c['valid_source']
        assert c['valid_destination']<=c['unique_destination_pixels']<=c['inside']
        # No live subscription heads or invalidation receipts in the raw stream dump.
        for key in ('source_recency','recency'):
            assert reply[key]['historical'] is (True if row['source']['sim_s']!=sim.d.time else None)
        records.append(reply)
        if len(records)==1:
            other=next(e for e in log if e['camera']==camera and e['state_id']!=regions.obs.identity.state_id)
            for patch in (address,dict(revision=other['revision']),dict(reference='other'),dict(region_id='foreign')):
                bad=call(dict(args,**patch))
                assert 'error' in bad and 'coverage' not in bad
assert records and not sim.ops
(out/'result.json').write_text(json.dumps(dict(run=run,records=records),allow_nan=False,indent=2))
print(len(entries),len(records),sum(r['recency']['historical'] is True for r in records),'4 invalid rejected')
