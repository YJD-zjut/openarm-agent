"""Evaluator-only. No policy import path consumes this output or geom identities."""
import json,sys,hashlib,os
from collections import Counter
from pathlib import Path
from PIL import Image
import numpy as np
from backend import make,mj,capture,contact_name
from rua_r04.stream import components
import cv2

def load(p):return json.loads(p.read_text())

def audit(p,base):
    rows=list(map(json.loads,(p/'stream.jsonl').open()))
    sid,cam,(x,y)=rows[0]['seed']
    hsv=cv2.cvtColor(np.asarray(Image.open(p/(sid+cam+'.png'))),cv2.COLOR_RGB2HSV)[y,x].tolist()
    m=make(load(p/'config.json'))
    d=mj.MjData(m)
    result=[]
    with np.load(p/'physics.npz') as a,np.load(base/'physics.npz') as b,mj.Renderer(m,height=480,width=640) as r:
        print('paired',[(k,np.array_equal(a[k],b[k])) for k in a.files])
        times={v:i for i,v in enumerate(a['time'])}
        for e in rows:
            c=e['camera']
            row=dict(camera=c,revision=e['revision'],time_s=e['time_s'],status=e['status'])
            result.append(row)
            f=p/'stream'/e['file']
            assert e['evidence']=='sha256:'+hashlib.sha256(f.read_bytes()).hexdigest()
            if e['time_s'] not in times:continue
            i=times[e['time_s']]
            for k in ('qpos','qvel','ctrl'):getattr(d,k)[:]=a[k][i]
            d.time=e['time_s']
            mj.mj_forward(m,d)
            rgb,z,T=capture(m,d,r,c)
            with np.load(f) as packet:
                if not all(np.array_equal(v,packet[k]) for k,v in [('rgb',rgb),('z',z),('T',T)]):
                    row['mismatch']=True
                    continue
            r.enable_segmentation_rendering()
            r.update_scene(d,camera=c)
            geoms=r.render().copy()
            r.disable_segmentation_rendering()
            ids=[g for g in np.unique(geoms[:,:,0]) if g>=0 and contact_name(m,int(g))=='block0']
            truth=np.isin(geoms[:,:,0],ids)&(geoms[:,:,1]==mj.mjtObj.mjOBJ_GEOM)
            lab,good,_=components(rgb,hsv)
            mask=np.isin(lab,good)
            row.update(visible=int(truth.sum()),selected=int(mask.sum()),overlap=int((mask&truth).sum()))
    Path(os.environ['R04_OUTPUT'],'audit.json').write_text(json.dumps(result))
    for c in ('d415','d435'):
        group=[x for x in result if x['camera']==c and 'visible' in x]
        print(c,'exact',len(group),'mismatch',sum(x.get('mismatch',False) for x in result if x['camera']==c),
              Counter((x['status'],bool(x['visible']),bool(x['overlap'])) for x in group))
        hits=[x for x in group if x['status']=='candidate']
        if hits:print('candidate pixels tp/fp/fn',*[sum(x[k] for x in hits)-(0 if k=='overlap' else sum(x['overlap'] for x in hits)) for k in ('overlap','selected','visible')])
        print('ms capture to publish median/p95',np.percentile([(x['published_ns']-x['captured_ns'])/1e6 for x in rows if x['camera']==c],[50,95]))
    for p in map(Path,sys.argv[3:]):
        a=[load(x) for x in p.glob('*.response.json')]
        print(p.name,len(a),sum(x['seconds'] for x in a),[sum(x.get('usage',{}).get(k,0) for x in a) for k in ('prompt_tokens','completion_tokens')],Counter(x.get('error') for x in a))


if __name__=='__main__':audit(*map(Path,sys.argv[1:3]))
