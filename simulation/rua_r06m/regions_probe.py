"""Developer read-only professional perception on archived motion evidence."""
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
import sys
import time

import numpy as np
from PIL import Image
from openarm_mcp.segment import segment
from rua_perception.observation import Observation,Identity
from .openarm_feed import OpenArmFeed
from .probability_regions import ProbabilityRegions,segment_observation


OUT=Path(os.environ['R04_OUTPUT'])

def controls():
    rgb=np.zeros((72,128,3),dtype='uint8');z=np.ones(rgb.shape[:2])
    k=np.array([[100.,0,60],[0,100.,30],[0,0,1.]])
    body=dict(state_id='test',time_s=1.,body_id='fixture')
    obs=Observation(Identity('test','test','d415',1.,'base','fixture'),rgb,z,k,np.eye(4),body)
    p=np.zeros(z.shape,dtype='float32')
    for i in range(40):
        x,y=2+(i%10)*12,2+(i//10)*15
        p[y:y+5,x:x+5]=.75
    p[65,115]=.8
    new=ProbabilityRegions(obs,p,'synthetic foreground',dict(fixture=True))
    original,masks=segment(obs.view,'synthetic foreground',prediction=(p,dict(fixture=True)))
    assert original['instances']==40 and len(masks)==32
    all_regions=new.page()
    assert all_regions['total_components']==41 and all_regions['returned']==41
    paged=[];cursor=0
    while True:
        batch=new.page(after=cursor,limit=7)
        paged.extend(batch['regions'])
        if batch['next_after'] is None:break
        cursor=batch['next_after']
    assert paged==all_regions['regions']
    assert sum(x['pixels'] for x in paged)==int((p>=.5).sum())==1001
    selected=new.page(min_pixels=20)
    assert selected['total_components']==41 and selected['returned']==40
    last=all_regions['regions'][-1]['region_id']
    assert new.mask(last).sum()==1
    checks=['old 40 area-eligible returns32','new includes41 including one-pixel','pagination lossless',
            'caller area filter reports total and returned','all1001pixels retained']
    for name,mutate in [('rgb',lambda:obs.rgb.__setitem__((0,0,0),1)),
                        ('depth',lambda:obs.view.depth.__setitem__((0,0),2))]:
        snapshot=deepcopy(obs)
        mutate()
        try:new.mask(last)
        except ValueError:checks.append(name+' source drift rejected')
        else:raise AssertionError(name)
        obs.rgb[:]=snapshot.rgb;obs.view.depth[:]=snapshot.view.depth
    foreign=ProbabilityRegions(obs,p,'different description',dict(fixture=True))
    try:foreign.mask(last)
    except ValueError:checks.append('cross-query region rejected')
    else:raise AssertionError('query')
    return dict(checks=checks,old_eligible=original['instances'],old_returned=len(masks),
                new_total=all_regions['total_components'],new_pages=len(paged))


def main(run):
    report=dict(controls=controls(),run=run.name,source=[],queries=['blue cube','banana'],
                scope='Developer queries, archived evidence, no new model policy/physics or target truth.')
    data=(run/'stream.jsonl').read_bytes()
    events=list(map(json.loads,data.splitlines()))
    report['stream_sha256']=sha256(data).hexdigest()
    reference,={e['reference'] for e in events}
    feed=OpenArmFeed(run,reference,('d415','d435'),lambda *a,**kw:None)
    for e in events:feed.add(e)
    feed.finish_publications()
    for revision in (1,2,37,38,65,66):
        feed.request(revision,'developer requested exact archive')
        chosen=feed.box.take();packet=chosen['source'];camera,=packet['views']
        obs=feed.observation(packet,camera)
        for query in report['queries']:
            start=time.monotonic_ns()
            regions=segment_observation(obs,query)
            result=regions.page()
            geometry=[]
            for candidate in result['regions']:
                try:g=regions.geometry(candidate['region_id'])
                except ValueError as exc:g=dict(error=str(exc))
                geometry.append(dict(region_id=candidate['region_id'],result=g))
            tag=str(revision)+'-'+query.replace(' ','_')
            np.savez_compressed(OUT/(tag+'.npz'),probability=regions.probability,labels=regions.labels)
            Image.fromarray(obs.rgb).save(OUT/(str(revision)+'-'+camera+'.png'))
            row=dict(revision=revision,camera=camera,time_s=obs.identity.time_s,query=query,
                     elapsed_s=(time.monotonic_ns()-start)/1e9,selected_source=packet,result=result,
                     geometry=geometry,output=tag+'.npz',output_sha256=sha256((OUT/(tag+'.npz')).read_bytes()).hexdigest())
            report['source'].append(row)
            print(revision,camera,query,result['total_components'],flush=True)
        feed.box.finish(chosen['seq'],'developer semantic read complete')
    (OUT/'result.json').write_text(json.dumps(report,indent=2,allow_nan=False))
    print('complete',len(report['source']),flush=True)


if __name__=='__main__':main(Path(sys.argv[1]))
