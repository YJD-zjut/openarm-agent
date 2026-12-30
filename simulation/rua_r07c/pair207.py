"""Registered matched offline probes. No execution client."""
import json,io,base64,time,http.client,sys
from pathlib import Path
from hashlib import sha256
from PIL import Image
import numpy as np

from r01_v2_count import count,usage

root=Path('runs/c2b53cd6ef934a9d985af3c4f6dd6e39')
out=Path('runs/R07PAIR207')
def make(mode,labels):
    w=json.loads((root/'16.wire').read_bytes())
    tool,user=w['messages'][-2:]
    meta=json.loads(tool['content'])
    digest=meta.pop('image_sha256')
    tool['content']=json.dumps(meta,separators=(',',':'))
    w['max_tokens']=4096
    # Cross-boot offline only: use archive hashes and recorded end clock.
    from rua_r07cm.gallery import sheet
    base=Path('rua_r07c/results/R07S209')
    end=json.loads((base/'history.json').read_text())['end']['wall_ns']
    manifest=(base/'originals.sha256').read_text().splitlines()
    def load(k):
        path=root/f'r05-frame-{k}.npz'
        raw=path.read_bytes()
        assert sha256(raw).hexdigest()+'  '+str(path.relative_to('runs')) in manifest
        with np.load(io.BytesIO(raw),allow_pickle=False) as z:
            assert z['step']==k and 0<int(z['capture_ns'])<=end
            return z['agentview'],{}
    grid,_,png=sheet(meta['steps'],load,native=True,labels=labels)
    if labels:assert grid['image_sha256']=='e60913e9728a1d5cbcee5d7d6d6d57cbb0d27b7c81f4b2b220571f098cfc52e9'
    assert grid['steps']==meta['steps']==list(range(15,66,5))
    if not labels:assert sha256(png).hexdigest()==digest
    im=Image.open(io.BytesIO(png)).convert('RGB')
    before=np.array(im)
    if mode!='native':
        blue=im.crop((58,246,70,260))
        red=im.crop((154,246,166,260))
        im.paste(blue,(154,246))
        if mode=='55':im.paste(red,(58,246))
    arr=np.array(im)
    assert [int(arr[253,x,0])>100 for x in (64,160)]==[mode=='55',mode=='native']
    delta=np.any(arr!=before,axis=-1)
    assert int(delta.sum())=={'55':130,'native':0,'blue':65}[mode]
    b=io.BytesIO()
    im.save(b,'PNG')
    user['content'][1]['image_url']['url']='data:image/png;base64,'+base64.b64encode(b.getvalue()).decode()
    return json.dumps(w).encode(),arr

def prepare():
    jobs=[]
    for i,mode in enumerate(('native','55','blue')):
        pair=[make(mode,bool(j)) for j in (0,1)]
        y,x=np.where(np.any(pair[0][1]!=pair[1][1],axis=-1))
        assert len(x) and (x%96<=43).all() and (y%96<=15).all()
        for raw,_ in pair[::(-1)**i]:jobs.append(raw)
    out.mkdir()
    for i,r in enumerate(jobs,207):(out/f'{i}.wire').write_bytes(r)
    (out/'inputs.json').write_text(json.dumps([sha256(r).hexdigest() for r in jobs]))
def run(first=207):
    for i,digest in enumerate(json.loads((out/'inputs.json').read_text()),first):
        r=(out/f'{i}.wire').read_bytes()
        assert sha256(r).hexdigest()==digest
        n=count(json.loads(r),{})
        assert n+4096<=32760
        (out/f'{i}.start').touch(exist_ok=False)
        c=http.client.HTTPConnection('127.0.0.1',11439,timeout=240)
        t=time.monotonic()
        try:
            c.request('POST','/v1/chat/completions',r,{'Content-Type':'application/json'})
            resp=c.getresponse()
            raw=resp.read()
            (out/f'{i}.response').write_bytes(raw)
            assert resp.status==200
            data=json.loads(raw)
            print(i,usage(n,data),round(time.monotonic()-t,3),flush=True)
        finally:c.close()
if __name__=='__main__':{'prepare':prepare,'run':run}[sys.argv[1]]()
