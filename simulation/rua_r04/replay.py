"""Same sensor packets for both versions, oracle joined only after estimates."""
import gzip, hashlib, json, os, sys
from collections import Counter
from pathlib import Path
import numpy as np
from PIL import Image
from rua_perception.observation import Identity,Observation
from rua_perception.state import SelfWorld
from rua_r04.stream import Stream, cue


def replay(p,old):
    m=SelfWorld()
    new=[]
    for x in old:
        packet=p/'stream'/x['file']
        assert 'sha256:'+hashlib.sha256(packet.read_bytes()).hexdigest()==x['evidence']
        with np.load(packet) as f:
            b=json.loads(str(f['body']))
            sid=b['state_id']
            assert sid==x['snapshot_id']==x['state_id'] and b['time_s']==x['time_s']
            assert int(f['capture_ns'])==x['captured_ns']<=x['received_ns']<=x['sensor_ready_ns']<=x['published_ns']
            c=x['camera']
            if not new or sid!=new[-1]['state_id']:m.record_body(b)
            obs=Observation(Identity(sid,sid,c,b['time_s'],'base',x['source']),f['rgb'],f['z'],f['K'],f['T'],b)
            m.attach(obs)
            if not new:
                seed,cam,pixel=x['seed']
                rgb=np.asarray(Image.open(p/(seed+cam+'.png')))[:,:,:3]
                sb=json.loads((p/(seed+'.body.json')).read_text())['measurement']
                T=json.loads((p/(seed+'.json')).read_text())['frames'][cam]['T_base_optical']
                assert c==cam and sb['time_s']==b['time_s']
                init=Observation(Identity(seed,seed,cam,sb['time_s'],'base',x['source']),rgb,
                                 np.load(p/(seed+cam+'.npy')),f['K'],np.array(T),sb)
                m.record_body(sb)
                m.attach(init)
                r=Stream(m,x['reference'],init,pixel,run=p.name)
                print('seed',cue(init,pixel),'delta_pixels',np.any(rgb!=obs.rgb,axis=2).sum())
            if new and x['time_s']!=new[-1]['time_s'] and b['operation_count']>ops:
                r.receipt(b['operation_count'],'boundary_only',x['time_s'])
            ops=b['operation_count']
            y=r.ingest(obs,x['captured_ns'],b['finger_contacts'],replay=True)
            assert y['calibration_sha256']==x['calibration_sha256']
            new.append(y)
            m._observations.pop((sid,c))
    return new


def evaluate(p,base):
    old=list(map(json.loads,(p/'stream.jsonl').open()))
    new=replay(p,old)
    out=Path(os.environ['R04_OUTPUT'])
    (out/'replay.json').write_text(json.dumps(new,allow_nan=False))
    truth={x['solve_s']:x['xyz_m'] for x in map(json.loads,gzip.open(p/'solve.jsonl.gz')) if x['target']=='block0'}
    radius=np.linalg.norm(json.loads((p/'config.json').read_text())['shapes09'][0][1])/2
    print('radius',radius,'inference',Counter(x['inference'] for x in new))
    for k,events in [('original',old),('replay',new)]:
        for cam in ('d415','d435'):
            a=[x for x in events if x['camera']==cam]
            d=[np.linalg.norm(np.asarray(x['visible_m'])-truth[x['time_s']]) for x in a if x['visible_m']]
            print(k,cam,Counter(x['status'] for x in a),'outside',sum(v>radius for v in d),'median,max m',
                  (np.median(d),max(d)) if d else None)
    with np.load(p/'physics.npz') as a,np.load(base/'physics.npz') as b:
        print('arrays',[(k,a[k].shape,np.array_equal(a[k],b[k])) for k in a.files])


if __name__=='__main__':evaluate(*map(Path,sys.argv[1:]))
