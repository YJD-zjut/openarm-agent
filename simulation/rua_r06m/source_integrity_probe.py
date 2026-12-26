"""Isolated mutable-view controls. Model outputs are synthetic, no real inference."""
from copy import deepcopy
from hashlib import sha256
import importlib.util
import json
import os
from pathlib import Path
import sys
import numpy as np
from rua_perception.observation import Identity,Observation


def fixture():
    rgb=np.zeros((32,40,3),dtype='uint8');depth=np.ones(rgb.shape[:2])
    K=np.array([[100.,0,20],[0,100.,16],[0,0,1.]])
    obs=Observation(Identity('s','s','d415',1.,'base','fixture'),rgb,depth,K,np.eye(4),dict(state_id='s',time_s=1.))
    p=np.zeros(depth.shape,dtype='float32');p[4:10,7:13]=.8
    return obs,p


def main(module_path,expected):
    spec=importlib.util.spec_from_file_location('fixed_probability_regions',module_path)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    records=[]
    # Same native input type, source pixels and supplied response map in each case.
    obs,p=fixture();baseline=module.ProbabilityRegions(obs,p,'fixture',dict(fixture=True))
    region=baseline.page()['regions'][0]['region_id']
    center=np.asarray(baseline.geometry(region)['geometry']['visible_centroid_m'])
    obs.view.xyz[:,:,0]+=1.
    try:
        later=np.asarray(baseline.geometry(region)['geometry']['visible_centroid_m'])
        records.append(dict(case='derived points changed after query',accepted=True,centroid_shift_m=(later-center).tolist()))
    except ValueError as exc:records.append(dict(case='derived points changed after query',accepted=False,error=str(exc)))
    for name,change in (
            ('derived points changed before query',lambda o:o.view.xyz.__iadd__(1.)),
            ('derived valid mask changed before query',lambda o:o.view.valid.__setitem__(slice(None),False)),
            ('camera matrix changed without points',lambda o:o.K.__setitem__((0,0),200.)),
            ('body time no longer matches capture',lambda o:o.body.__setitem__('time_s',2.))):
        obs,p=fixture();change(obs)
        try:
            module.ProbabilityRegions(obs,p,'fixture',dict(fixture=True)).page()
            records.append(dict(case=name,accepted=True))
        except ValueError as exc:records.append(dict(case=name,accepted=False,error=str(exc)))
    obs,p=fixture();calls=[]
    def model_spy(view,queries):
        calls.append(dict(seen_rgb_differs=not np.array_equal(view.image[:,:,::-1],obs.rgb)))
        return [(p,dict(fixture=True))]
    module.predict=model_spy
    obs.view.image[0,0,0]=255
    try:
        module.segment_observation(obs,'fixture').page()
        records.append(dict(case='model input differs from source RGB',accepted=True,model_spy=calls))
    except ValueError as exc:records.append(dict(case='model input differs from source RGB',accepted=False,error=str(exc),model_spy=calls))
    for name,field in (('label cache changed','labels'),('probability cache changed','probability'),('component stats changed','stats')):
        obs,p=fixture();obj=module.ProbabilityRegions(obs,p,'fixture',dict(fixture=True))
        key=obj.page()['regions'][0]['region_id']
        try:
            getattr(obj,field).flat[0]=7
            obj.page();obj.mask(key)
            records.append(dict(case=name,accepted=True))
        except ValueError as exc:records.append(dict(case=name,accepted=False,error=str(exc)))
    for name,field in [('derived points changed during inference','xyz'),('image view changed during inference','image')]:
        obs,p=fixture()
        def changing_spy(view,queries):
            if field=='xyz':view.xyz[:,:,0]+=1.
            else:view.image[0,0,0]=255
            return [(p,dict(fixture=True))]
        module.predict=changing_spy
        try:
            module.segment_observation(obs,'fixture').page()
            records.append(dict(case=name,accepted=True))
        except ValueError as exc:records.append(dict(case=name,accepted=False,error=str(exc)))
    # A note does not change calibrated sensor data or its physical identity.
    obs,p=fixture();legitimate=module.ProbabilityRegions(obs,p,'fixture',dict(fixture=True))
    original=legitimate.page();obs.view.source['comment']='non-measurement annotation'
    assert legitimate.page()==original
    expect=expected=='old'
    assert all(r['accepted']==expect for r in records),records
    out=Path(os.environ['R04_OUTPUT'])
    report=dict(source_file=str(module_path),sha256=sha256(Path(module_path).read_bytes()).hexdigest(),expect=expected,cases=records,unrelated_annotation_allowed=True,
                scope='Synthetic response maps and copied in-memory observations. No original evidence changed, model forward, physical step or security boundary claim.')
    (out/'result.json').write_text(json.dumps(report,indent=2,allow_nan=False))
    print(expected,len(records),'matched expectations',flush=True)


if __name__=='__main__':main(Path(sys.argv[1]),sys.argv[2])
