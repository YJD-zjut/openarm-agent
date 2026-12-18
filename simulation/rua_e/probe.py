"""Read-only counterexamples and actual cross-body RGB-D queries."""
import hashlib
import json
from pathlib import Path
import sys
import numpy as np
from PIL import Image
from rua_e.evidence import state,region
from rua_perception.observation import Observation,Identity
from rua_perception.state import SelfWorld
from rua_perception.multiscale import scaled_K
from rua_perception.professional import delegate

def read(p):
    return json.loads(p.read_bytes())

def panda(root):
    e,=[e for e in map(json.loads,next(root.glob('?'*32+'.jsonl')).open())
        if e['kind']=='sample' and e['source_index']==3]
    b=e['state']
    body=dict(body_id='Panda',state_id=b['id'],frame='world',time_s=b['time'],
              tcp_m=b['eef'],gap_m=b['gap_m'])
    memory=SelfWorld()
    memory.record_body(body)
    results={}
    with np.load(root/'3.npz') as z:
        assert z['time']==b['time'] and np.array_equal(z['eef'],b['eef'])
        for k,h in e['hashes'].items():
            assert hashlib.sha256(z[k].tobytes()).hexdigest()==h
        for cam in ('agentview','robot0_eye_in_hand'):
            i=Identity(e['snapshot_id'],b['id'],cam,b['time'],'world','Panda-R02')
            obs=Observation(i,z[cam],z[cam+'_z'],z[cam+'_K'],z[cam+'_T'],body)
            memory.attach(obs)
            y,x=np.array(obs.view.valid.shape)//2
            mask=np.zeros_like(obs.view.valid)
            mask[y,x]=True
            rec=region(memory,obs,mask,b['id'])
            sample=state(memory,i.snapshot_id,cam,b['id'],[int(x),int(y)])
            assert rec['visible_median_m']==sample['surface']['surface_m']
            assert state(memory,i.snapshot_id,cam,'later')['source']['historical']
            results[cam]=sample
    return results

def archived(root,sid,cam,memory):
    b=read(root/(sid+'.body.json'))['measurement']
    frame=read(root/(sid+'.json'))['frames'][cam]
    assert b['state_id']==sid and frame['sim_time']==b['time_s']
    memory.record_body(b)
    stem=root/(sid+cam)
    z=np.load(stem.with_suffix('.npy'))
    K=scaled_K(frame['components']['intrinsics'],*z.shape[::-1])
    obs=Observation(Identity(sid,sid,cam,b['time_s'],'base','OpenArm replay'),
                    np.asarray(Image.open(stem.with_suffix('.png'))),z,K,frame['T_base_optical'],b)
    memory.attach(obs)
    return obs

def compare(root,out):
    e=read(root/'events.json')
    mem=SelfWorld()
    first,last=[v['snapshot_id'] for v in e['observations']]
    rows={}
    for sid,cam in ((first,'d415'),(first,'d435'),(last,'d435')):
        obs=archived(root,sid,cam,mem)
        surfaces=read(root/(sid+'.surfaces.json'))[cam]
        def link(m):
            return region(mem,obs,m,last,surfaces)
        name=sid+cam
        queries=['yellow box','blue cube','pink banana']
        report,_=delegate(obs,queries,out/name,link=link)
        rows[name]=[dict(query=q,peak=v['max_response'],regions=[
            dict(pixels=r['features']['pixels'],centres=[c['index'] for c in r['evidence']['correspondence']
                                                       if c['centre_in_mask']])
            for r in v['regions']]) for q,v in zip(queries,report['results'])]
        if cam=='d415':
            # A deliberately merged mask cannot establish a single object.
            m=np.zeros_like(obs.view.valid)
            for item in surfaces:
                u,v=map(int,item['uv'])
                m[v,u]=True
            result=link(m)
            assert result['identity'] is None and sum(c['centre_in_mask'] for c in result['correspondence'])==2
            assert result['source']['historical']
            u,v=map(int,surfaces[1]['uv'])
            box=[u-90,v-65,u+90,v+65]
            instances=obs.segment_region(box)['instances']
            rows['grabcut']=[link(x['mask']) for x in instances]
            np.savez_compressed(out/'roi.npz',box=box,**{str(i):x['mask'] for i,x in enumerate(instances)})
    return rows

if __name__=='__main__':
    out=Path(sys.argv[1])
    out.mkdir(exist_ok=False)
    base=Path(__file__).resolve().parents[1]
    p=panda(base/'r02_h_review/11871ad4ee2f47ea957915665a716703')
    (out/'panda.json').write_text(json.dumps(p,indent=2))
    data=compare(base/'runs/56929c217348457aa646381ad5affd28',out)
    (out/'comparison.json').write_text(json.dumps(data,indent=2))
