"""Synthetic tool caller using real isolated cameras and local professional model.

Not autonomous behavior. No VLM, server or dispatched movement.
"""
import base64
from copy import deepcopy
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
from types import SimpleNamespace

from jsonschema import Draft202012Validator
import numpy as np
from PIL import Image
from .autonomous import PreviewRelocate
from .local_regions import LocalRegions,recency


def main():
    out=Path(os.environ['R04_OUTPUT'])
    old=PreviewRelocate(semantic_port=19156)
    candidate=LocalRegions(semantic_port=19156)
    baseline=old.setup();cfg,api,prompt,budget=candidate.setup()
    old_tools={r['function']['name']:r for r in baseline[1]}
    tools={r['function']['name']:r for r in api}
    assert len(tools)==len(api) and old_tools=={k:tools[k] for k in old_tools}
    assert (cfg,prompt,budget)==(baseline[0],baseline[2],baseline[3])
    for t in tools.values():Draft202012Validator.check_schema(t['function']['parameters'])
    sim=candidate.sim_class(cfg)
    calls=[]
    initial=sim.d.time
    def call(name,args):
        Draft202012Validator(tools[name]['function']['parameters']).validate(args)
        before=(len(sim.ops),float(sim.d.time),sim.locked)
        result=candidate.call(sim,name,args,[])
        images=candidate.images_for(sim,name,args,result)
        assert before==(len(sim.ops),float(sim.d.time),sim.locked)
        assert not result.get('dispatched') and result.get('recency',{}).get('action_authorization') is None
        calls.append(dict(name=name,args=args,result=deepcopy(result),images=[dict(type=x['type'],sha256=sha256(x.get('text',x.get('image_url',{}).get('url','')).encode()).hexdigest()) for x in images]))
        return result,images
    try:
        candidate.started(sim)
        sim.get_robot_snapshot();sid=sim.snap
        result,_=call('segment_evidence',dict(source_kind='snapshot',camera='d415',snapshot_id=sid,description='blue cube'))
        assert 'error' not in result
        key=result['query_id'];obs=sim.cameras_by_id[sid,'d415']
        assert result['result']['source']['body']==sim.memory.body(sid)['measurement']
        assert result['result']['source']['body']['joints']
        assert result['result']['source']['body']['tcp_m']
        meta=json.loads((sim.run/'local-semantic-regions'/(key+'.json')).read_bytes())
        raw=sim.run/'local-semantic-regions'/meta['source_file']
        assert sha256(raw.read_bytes()).hexdigest()==meta['source_sha256']
        with np.load(raw,allow_pickle=False) as saved:
            assert np.array_equal(saved['rgb'],obs.rgb)
            assert np.array_equal(saved['z'],obs.view.depth,equal_nan=True)
            assert json.loads(str(saved['body']))==sim.memory.body(sid)['measurement']
        all_regions=result['result']['regions']
        read,_=call('read_semantic_regions',dict(query_id=key,limit=1))
        assert read['result']['total_components']==len(all_regions)
        if all_regions:
            region=all_regions[0]['region_id']
            read,images=call('read_semantic_regions',dict(query_id=key,region_id=region,include_mask=True))
            assert 'error' not in read and len(images)==2
            encoded=images[-1]['image_url']['url'].split(',',1)[1]
            mask=np.asarray(Image.open(BytesIO(base64.b64decode(encoded))))
            assert mask.shape==obs.view.depth.shape and int((mask>0).sum())==all_regions[0]['pixels']
        sim.get_robot_snapshot();next_id=sim.snap
        assert next_id!=sid
        historical,_=call('read_semantic_regions',dict(query_id=key))
        assert historical['recency']['same_sim_time'] is True
        assert historical['recency']['matches_active_action_snapshot'] is False
        simulated=recency(SimpleNamespace(d=SimpleNamespace(time=obs.identity.time_s+1),snap=sid),obs)
        assert simulated['historical'] is True and simulated['matches_active_action_snapshot'] is True
        watch=sim.watch_cameras(['d415','d435'])
        stream,_=call('segment_evidence',dict(source_kind='recorded_view',camera='d415',reference=watch['reference'],revision=1,description='blue cube'))
        assert 'error' not in stream
        for name,args in [
            ('segment_evidence',dict(source_kind='recorded_view',camera='d435',reference=watch['reference'],revision=1,description='blue cube')),
            ('segment_evidence',dict(source_kind='snapshot',camera='d415',snapshot_id=sid,reference=watch['reference'],description='blue cube')),
            ('read_semantic_regions',dict(query_id='0'*64)),
            ('read_semantic_regions',dict(query_id=key,region_id=stream['query_id']+':1')),
            ('read_semantic_regions',dict(query_id=key,include_mask=True))]:
            error,_=call(name,args);assert 'error' in error
        summary=dict(run=sim.run.name,old_tools=len(old_tools),tools=len(tools),old_specs_and_cfg_unchanged=True,
            simulation_interval=[initial,float(sim.d.time)],dispatched_operations=len(sim.ops),locked=sim.locked,
            positive_regions=len(all_regions),professional_calls=2,calls=calls,
            synthetic_later_clock=simulated,source_scope='Real MuJoCo camera startup at fixed posture, synthetic caller. No autonomous model or commanded movement.')
        (out/'result.json').write_text(json.dumps(summary,indent=2,allow_nan=False))
        assert not sim.ops and not sim.locked
        print(sim.run,summary['old_tools'],summary['tools'],len(calls),len(all_regions),flush=True)
    finally:sim.close()


if __name__=='__main__':main()
