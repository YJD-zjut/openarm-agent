"""Run from simulation, optional extracted evidence directory instead of runs."""
import sys,json,hashlib,base64,io
from pathlib import Path
from PIL import Image
import numpy as np
def check(root):
    images=[]
    for i in range(201,205):
        d=root/f'R07H{i}'
        raw=(d/'input.wire').read_bytes()
        assert hashlib.sha256(raw).hexdigest()==json.loads((d/'result.json').read_text())['sha256']
        w=json.loads(raw)
        msg=w['messages']
        url=msg[-1]['content'][1]['image_url'].pop('url')
        grid=json.loads(msg[-2]['content'])
        assert grid['steps']==list(range(15,66,5)) and grid['tile_wh']==[96,96] and grid['columns']==4
        im=np.array(Image.open(io.BytesIO(base64.b64decode(url.split(',')[1]))).convert('RGB'))
        assert im.shape==(384,384,3)
        if images: assert w==reference
        reference=w
        images.append(im)
    for a,b in [(0,3),(0,1),(1,2),(0,2)]:
        delta=np.any(images[a]!=images[b],axis=-1)
        y,x=np.where(delta)
        print(a+201,b+201,'pixels',len(x),'bbox inclusive', [x.min(),y.min(),x.max(),y.max()] if len(x) else None,
              'changed steps',sorted({grid['steps'][j] for j in (y//96)*4+x//96}))
    assert np.array_equal(images[0],images[3])
    assert np.array_equal(images[0][192:288,:96],images[2][192:288,:96])
    assert np.array_equal(images[2][265:279,174:186],images[0][246:260,154:166])
if __name__=='__main__':check(Path(sys.argv[1] if len(sys.argv)>1 else 'runs'))
