"""Independent read-only M07 check from Git. No model or controller imports."""
import hashlib, io, json, subprocess, sys, tarfile
import numpy as np
from PIL import Image
from scipy import ndimage


def check(flag):
    if not flag:
        raise ValueError('M07 inconsistent evidence')


def review(repo):
    def get(name):
        return subprocess.check_output(['git','-C',repo,'show','ee1f11f9:research/r06_monitor/M07-REGIONS/'+name])
    def digest(b):return hashlib.sha256(b).hexdigest()
    def manifest(data):
        return {k:v for v,k in (l.split() for l in data.decode().splitlines())}
    raw=get('originals.tar.xz')
    check(digest(raw)=='89334805b1f871827046f4acc535997df679ed63b494466f555bcd65da03be63')
    with tarfile.open(fileobj=io.BytesIO(raw),mode='r|xz') as t:
        files={}
        for f in t:
            if f.isfile():
                check(f.name not in files)
                files[f.name]=t.extractfile(f).read()
    old=manifest(get('full.sha256'))
    check(len(old)==24)
    for prefix,count in [('inputs',7),('outputs',24)]:
        entries=manifest(files[prefix+'.sha256'])
        check(len(entries)==count)
        for name,h in entries.items():
            check(name.startswith(prefix+'/') and digest(files[name])==h)
            if prefix=='outputs': check(old[name.split('/',1)[1]]==h)
    report=json.loads(files['outputs/result.json'])
    check(files['outputs/result.json']==get('result.json'))
    cases={}
    for row in report['source']:
        cam=row['camera']
        view=row['selected_source']['views'][cam]
        key=(row['revision'],cam,row['query'])
        check(view['revision']==key[0] and key not in cases)
        src=files['inputs/stream/'+view['file']]
        check(view['evidence']=='sha256:'+digest(src))
        out=files['outputs/'+row['output']]
        check(digest(out)==row['output_sha256'])
        with np.load(io.BytesIO(src)) as x,np.load(io.BytesIO(out)) as y:
            rgb=np.array(Image.open(io.BytesIO(files[f'outputs/{key[0]}-{cam}.png'])))
            check(np.array_equal(rgb,x['rgb']))
            p=y['probability']
            result=row['result']
            check(p.shape==rgb.shape[:2] and np.isfinite(p).all() and result['threshold']==.5)
            labels,n=ndimage.label(p>=.5,structure=np.ones((3,3)))
            check(n==result['total_components']==len(result['regions']))
            seen=set()
            for region in result['regions']:
                mask=y['labels']==region['label']
                yy,xx=np.nonzero(mask)
                k=labels[yy[0],xx[0]]
                check(k and k not in seen and np.array_equal(labels==k,mask))
                seen.add(k)
                check(region['pixels']==len(xx) and region['bbox_xyxy']==[xx.min(),yy.min(),xx.max()+1,yy.max()+1])
            check(np.array_equal(labels>0,y['labels']>0))
            cases[key]=n
    check(len(cases)==12 and len({k[:2] for k in cases})==6 and len({k[2] for k in cases})==2)
    print(json.dumps([list(k)+[v] for k,v in cases.items()]))


if __name__=='__main__': review(sys.argv[1])
