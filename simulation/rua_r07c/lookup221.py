"""Original post-placement requests. No model-visible answers, no dispatch."""
from pathlib import Path
import json,base64,io,sys
import numpy as np
from hashlib import sha256
from rua_r07cm.gallery import sheet
from rua_r07c import pair207 as runner
root=runner.root
out=runner.out=Path('runs/R07LOOK221')
base=Path('rua_r07c/results/R07S209')
manifest=(base/'originals.sha256').read_text().splitlines()
def read(name):
    p=root/name
    raw=p.read_bytes()
    assert sha256(raw).hexdigest()+'  '+str(p.relative_to('runs')) in manifest
    return raw
def prepare():
    history=json.loads((base/'history.json').read_text())
    jobs=[]
    for t in [22,24,26]:
        w=json.loads(read(f'{t}.wire'))
        w['max_tokens']=4096
        tool,user=w['messages'][-2:]
        g=json.loads(tool['content'])
        img=user['content'][1]['image_url']
        digest=g.pop('image_sha256')
        assert sha256(base64.b64decode(img['url'].split(',')[1])).hexdigest()==digest
        tool['content']=json.dumps(g,separators=(',',':'))
        def load(k):
            assert t in history['sources'][str(k)]['gallery']
            with np.load(io.BytesIO(read(f'r05-frame-{k}.npz'))) as z:
                assert int(z['step'])==k
                return z[g['camera']],{}
        for label in ([True,False] if t==24 else [False,True]):
            grid,_,png=sheet(g['steps'],load,native=True,labels=label)
            if not label:assert grid['image_sha256']==digest
            img['url']='data:image/png;base64,'+base64.b64encode(png).decode()
            jobs.append(json.dumps(w).encode())
    out.mkdir()
    for i,r in enumerate(jobs,221):(out/f'{i}.wire').write_bytes(r)
    (out/'inputs.json').write_text(json.dumps([sha256(r).hexdigest() for r in jobs]))
if __name__=='__main__':
    if sys.argv[1]=='prepare':prepare()
    elif sys.argv[1]=='run':runner.run(221)
