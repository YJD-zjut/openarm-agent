"""Retrospective view geometry on all E04 captures. No policy call, control or unknown replay."""
from pathlib import Path
from hashlib import sha256
import os,sys,json
from PIL import Image
import numpy as np
from rua_perception.observation import Observation,Identity
from .clip_local_service import Resident
from .probability_regions import segment_observation
from .cross_view import coverage

out=Path(os.environ['R04_OUTPUT'])
root=Path(sys.argv[1])
assert root.name=='50196b19cf954b949147f46382f3b97b'
def read(name):return json.loads((root/name).read_bytes())
def digest(path):return sha256(path.read_bytes()).hexdigest()
cal=read('camera_model.json')
ids=[p.name.split('.')[0] for p in root.glob('*.body.json')]
ids.sort(key=lambda i:(read(i+'.body.json')['measurement']['time_s'],i))
assert len(ids)==7 and ids[:2]==['a4c61a060d4046109ee56ff61ad19f57','0866455c032d4114a268729c5e20ed0a']
results=[]
sources={'camera_model.json':digest(root/'camera_model.json')}
with Resident(out/'professional-service',out.name,'cpu') as client:
    for sid in ids:
        obs={}
        body=read(sid+'.body.json')['measurement']
        frames=read(sid+'.json')
        assert frames['snapshot_id']==sid and body['state_id']==sid
        for camera in ('d415','d435'):
            c=cal[camera]
            K=np.array([[c['fx'],0,c['ppx']-.5],[0,c['fy'],c['ppy']-.5],[0,0,1.]])
            f=frames['frames'][camera]
            assert f['revision']==sid+camera and f['camera_name']==camera and f['sim_time']==body['time_s']
            for path in (sid+'.body.json',sid+'.json',sid+camera+'.png',sid+camera+'.npy'):
                sources[path]=digest(root/path)
            rgb=np.asarray(Image.open(root/(sid+camera+'.png')).convert('RGB'))
            z=np.load(root/(sid+camera+'.npy'),allow_pickle=False)
            assert z.shape==(c['height'],c['width'])
            obs[camera]=Observation(Identity(sid,sid,camera,body['time_s'],'base','OpenArm MuJoCo'),
                   rgb,z,K,np.asarray(f['T_base_optical']),body)
        for camera,other in [('d415','d435'),('d435','d415')]:
            r=segment_observation(obs[camera],'blue cube',predictor=client.predict)
            page=r.page()
            measures=[]
            for item in page['regions']:
                mask=r.mask(item['region_id'])
                valid=int((mask & obs[camera].view.valid).sum())
                borders=[int(x.sum()) for x in (mask[0],mask[-1],mask[:,0],mask[:,-1])]
                measures.append(dict(borders_top_bottom_left_right=borders,valid=valid,
                    projected=coverage(r,item['region_id'],obs[other]) if valid else None))
            path=out/(sid+camera+'.npz')
            np.savez_compressed(path,labels=r.labels,probability=r.probability)
            results.append(dict(sid=sid,camera=camera,t=body['time_s'],regions=page,measurements=measures,
                    archive=path.name,sha256=digest(path),rgb_sha256=sha256(obs[camera].rgb.tobytes()).hexdigest()))
            print(sid[:6],camera,len(measures),[(m['valid'],m['projected']['inside'] if m['projected'] else None,m['borders_top_bottom_left_right'][1]) for m in measures],flush=True)
    assert len(client.records)==len(results)
    (out/'records.json').write_text(json.dumps(client.records,allow_nan=False))
(out/'result.json').write_text(json.dumps(dict(run=root.name,rows=results,sources=sources),allow_nan=False))
