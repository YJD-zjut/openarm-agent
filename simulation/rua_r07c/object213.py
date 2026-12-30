"""Object attribution challenge. Synthetic diagnostics only, no action client."""
from rua_r07c.pair207 import make
from pathlib import Path
import io,base64,json,sys,hashlib
from PIL import Image
import numpy as np
import rua_r07c.pair207 as runner

def build(step,labels):
    raw,a=make('native' if step==60 else '55',labels)
    w=json.loads(raw)
    # Keep the cube blue in the negative condition. Reorder the same RGB
    # pixels into an elongated 2-row floor mark, not another cube.
    x=154 if step==60 else 58
    other=58 if step==60 else 154
    # Spread the second patch into two rows in BOTH conditions.
    b=a.copy()
    left=x-52
    red=a[246:260,x:x+12].reshape(2,84,3)
    blue=a[246:260,other:other+12].reshape(2,84,3)
    b[276:278,left:left+84]=blue
    c=b.copy()
    c[246:260,x:x+12]=blue.reshape(14,12,3)
    c[276:278,left:left+84]=red
    assert np.array_equal(np.sort(b.view("V3").ravel()),np.sort(c.view("V3").ravel()))
    for im in [b,c]:
        buf=io.BytesIO()
        Image.fromarray(im).save(buf,'PNG')
        w['messages'][-1]['content'][1]['image_url']['url']='data:image/png;base64,'+base64.b64encode(buf.getvalue()).decode()
        yield json.dumps(w).encode()

if __name__=='__main__':
    out=runner.out=Path('runs/R07OBJECT213')
    if sys.argv[1]=='prepare':
        jobs=[]
        for step,labels,order in [(60,False,1),(60,True,-1),(55,True,1),(55,False,-1)]:
            jobs.extend(list(build(step,labels))[::order])
        out.mkdir()
        for i,r in enumerate(jobs,213):(out/f'{i}.wire').write_bytes(r)
        (out/'inputs.json').write_text(json.dumps([hashlib.sha256(r).hexdigest() for r in jobs]))
    elif sys.argv[1]=='run':runner.run(213)
