"""Post-run only. Miss, ambiguity and wrong identity are separate outcomes."""
from collections import Counter
import hashlib,json,os,sys
from pathlib import Path
import cv2
from PIL import Image
import numpy as np
from rua_r04.stream import components

def rows(f):
    return list(map(json.loads,f.read_text().splitlines()))

def score(p,base):
    orig=rows(base/'stream.jsonl')
    ev=rows(p/'stream.jsonl')
    links=rows(p/'evaluation'/'links.jsonl')
    assert len(set(x['file'] for x in links))==len(ev)
    with np.load(p/'physics.npz') as a,np.load(base/'physics.npz') as b:
        print('trajectory',[(k,np.array_equal(a[k],b[k])) for k in a.files])
    sid,cam,(x,y)=ev[0]['seed']
    hsv=cv2.cvtColor(np.asarray(Image.open(p/(sid+cam+'.png'))),cv2.COLOR_RGB2HSV)[y,x].tolist()
    results=[]
    for a,b,c in zip(ev,orig,links,strict=True):
        assert (a['time_s'],a['camera'])==(b['time_s'],b['camera'])
        assert (a['state_id'],a['camera'],a['file'])==(c['state'],c['camera'],c['file'])
        f=p/'stream'/a['file']
        g=p/'evaluation'/c['file']
        assert a['evidence']==c['evidence']=='sha256:'+hashlib.sha256(f.read_bytes()).hexdigest()
        assert c['sha256']==hashlib.sha256(g.read_bytes()).hexdigest()
        with np.load(f) as src,np.load(g) as masks,np.load(base/'stream'/b['file']) as other:
            equal=all(np.array_equal(src[k],other[k]) for k in ('rgb','z','K','T'))
            labels,ids,_=components(src['rgb'],hsv)
            assert len(ids)==len(a['boxes_xywh'])
            target=masks['block0']
            assigned=np.isin(labels,ids) if a['status']=='candidate' else np.zeros_like(target)
            row=dict(revision=a['revision'],t=a['time_s'],camera=a['camera'],status=a['status'],
                     identity=a['identity'],same_sensors=equal,truth=int(target.sum()),
                     tp=int((target&assigned).sum()),fp=int((~target&assigned).sum()),
                     fn=int((target&~assigned).sum()),neighbor=int((assigned&masks['block1']).sum()))
            results.append(row)
    Path(os.environ['R04_OUTPUT'],'pixel.json').write_text(json.dumps(results))
    for cam in ('d415','d435'):
        seq=[r for r in results if r['camera']==cam]
        print(cam,len(seq),'identical',sum(r['same_sensors'] for r in seq),
              Counter((r['status'],bool(r['truth']),bool(r['tp'])) for r in seq))
        for mode in ('all','candidate'):
            print(mode,{k:sum(r[k] for r in seq if mode=='all' or r['status']==mode) for k in ('tp','fp','fn','neighbor')})
        print('visibility transitions',[(r['t'],bool(r['truth']),r['identity']) for u,r in zip(seq,seq[1:]) if bool(u['truth'])!=bool(r['truth'])])


if __name__=='__main__':score(*map(Path,sys.argv[1:]))
