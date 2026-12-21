"""Post hoc only. Compare two known fixture boxes against measured depth; no object labels to policy."""
import json,os,sys,hashlib
from pathlib import Path
import numpy as np
from scipy.spatial.transform import Rotation
from rua_r04a.panda_files import archive
from rua_e.tasks import task

def front(obj,size,origin,ray):
    inv=Rotation.from_quat(np.roll(obj['quat'],-1)).inv()
    p=inv.apply(origin-obj['xyz'])
    v=inv.apply(ray)
    lo=0.;hi=np.inf
    for a,b,w in zip(p,v,size,strict=True):
        if abs(b)<1e-12:
            if abs(a)>w/2:return None
            continue
        i,j=sorted(((-w/2-a)/b,(w/2-a)/b))
        lo=max(lo,i);hi=min(hi,j)
    return float(lo) if hi>=lo else None

def audit(t):
    original,inputs=map(Path,sys.argv[1:3])
    p=original/'r03c_data'/t
    d=inputs/'r04b_checks'/t
    files,n,wire,data=archive(p)
    raw=next(p.glob('?'*32+'.jsonl'))
    assert hashlib.sha256(raw.read_bytes()).hexdigest()==files[raw.name]
    samples=list(map(json.loads,raw.read_bytes().splitlines()))
    cfg=task('E02','hold')[0]
    assert json.loads((p/'config.json').read_bytes())['r03e_boxes']=='E02'
    physical={round(r['time']*20):r for r in data('a11.jsonl') if r['terminal']}
    for k,body in enumerate(('19','21')):
        assert np.allclose(physical[10]['objects'][body]['xyz'][:2],cfg['objects'][k][:2],atol=.001)
    ledger=[]
    for packet in json.loads((d/'index.json').read_bytes()):
        f=d/packet['source']
        assert hashlib.sha256(f.read_bytes()).hexdigest()==packet['extracted_sha256']
        step=packet['step']
        r=physical[step]
        queries=[e['result']['query'] for e in samples if e['kind']=='metric' and e['result']['query']['snapshot_id']==packet['snapshot']]
        queries.append(dict(x=210,y=225,camera='agentview',probe=True))
        with np.load(f) as z:
            for q in queries:
                cam=q['camera']
                K,T,depth=[z[cam+s] for s in ('_K','_T','_z')]
                row=dict(step=step,query=q,points=[])
                for y in range(q['y']-1,q['y']+2):
                    for x in range(q['x']-1,q['x']+2):
                        variants=[]
                        for offset in (0.,.5,-.5):
                            v=T[:3,:3]@np.linalg.solve(K,[x+offset,y+offset,1.])
                            hits=[]
                            for k,b in enumerate(('19','21')):
                                a=front(r['objects'][b],cfg['shapes09'][k][1],T[:3,3],v)
                                if a is not None:hits.append((a,b))
                            if hits:
                                axial,b=min(hits)
                                variants.append([b,round(1000*(float(depth[y,x])-axial),5)])
                            else:variants.append(None)
                        row['points'].append(dict(x=x,y=y,depth=float(depth[y,x]),variants=variants))
                ledger.append(row)
                if (x-1,y-1)==(200,220) or q.get('probe'):
                    print(t,step,q['x'],[a['variants'][0] for a in row['points']] if q['x']==200 else row['points'][4]['variants'][0])
    (Path(os.environ['R04_OUTPUT'])/(t+'.json')).write_text(json.dumps(ledger))
    for i in range(3):
        hits=[a['points'][4]['variants'][i] for a in ledger if not a['query'].get('probe')]
        print(t,i,len(hits),[v for v in hits if v])
for t in ('R04S151','R04S152'):audit(t)
