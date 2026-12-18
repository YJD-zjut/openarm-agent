"""Isolated additional LIBERO initial states, same task, optics and body guards."""
import hashlib
import io
import json
import pickletools
import zipfile
from pathlib import Path
import numpy as np
from r02_family import PINS

ROOT=Path('runs/cross14')
SOURCE='b987f7b11e8f9b47353cd7882e1da38ecdf6ec9715ad8a84346583ea71049fd3'
LAYOUTS={5100:0,5101:1}

def files(scene):
    idx=LAYOUTS[scene]
    base=ROOT/'3502'
    raw={k:(base/k).read_bytes() for k in PINS}
    if any(hashlib.sha256(raw[k]).hexdigest()!=v for k,v in PINS.items()):
        raise ValueError('reference changed')
    info=json.loads(raw['source.json'])
    f=next(Path('../../v10/benchmark/lib').glob('python*/site-packages/libero/libero/init_files/'+info['task']+'.pruned_init'))
    src=f.read_bytes()
    if hashlib.sha256(src).hexdigest()!=SOURCE:raise ValueError('unknown source')
    # The pinned archive contains a single contiguous 50x110 little-endian array.
    # No pickle execution or torch dependency in the simulator.
    with zipfile.ZipFile(io.BytesIO(src)) as z:
        blob,=(v.encode('latin1') for op,v,_ in pickletools.genops(z.read('archive/data.pkl'))
               if op.name=='BINUNICODE' and len(v)==50*110*8)
    rows=np.frombuffer(blob,dtype='<f8').reshape(50,110)
    if not np.array_equal(rows[6:7],np.load(io.BytesIO(raw['states.npy']),allow_pickle=False)):
        raise ValueError('source decoding')
    out=io.BytesIO()
    np.save(out,rows[idx:idx+1],allow_pickle=False)
    raw.update({'states.npy':out.getvalue(),'source.json':json.dumps(dict(info,index=idx)).encode()})
    return raw

def config(scene):
    return dict(fixture14=scene,initial=0,r03=True,r02_hand=True,r03d_layout=LAYOUTS[scene])

def verify(states,cfg,index,d46,cap):
    scene=int(Path(states).parent.name)
    if (scene not in LAYOUTS or cfg!=config(scene) or index!=0 or not d46 or cap!=375 or
            Path(states).resolve()!=(ROOT/str(scene)/'states.npy').resolve()):
        raise ValueError('not isolated R03-D')
    for name,content in files(scene).items():
        if Path(states).with_name(name).read_bytes()!=content:raise ValueError('changed input '+name)

if __name__=='__main__':
    for scene in LAYOUTS:
        root=ROOT/str(scene)
        data=files(scene)
        if not root.exists():
            root.mkdir()
            for key,value in data.items():
                with (root/key).open('xb') as f:f.write(value)
        verify(root/'states.npy',config(scene),0,True,375)
        print(scene,hashlib.sha256(data['states.npy']).hexdigest())
