import json,hashlib
from pathlib import Path
import numpy as np
from r03c import Body
from r03_plan import predict

def replay(tag,frame,index):
    root=Path('r03c_data')
    info=json.loads((root/(tag+'.json')).read_bytes())
    base=Path('runs')/info['id']
    hashes=json.loads((root/tag/'files.json').read_bytes())
    for n in ('actual.xml',frame):
        assert hashlib.sha256((base/n).read_bytes()).hexdigest()==hashes[n]
    cmd=info['commands'][index]['cmd']
    with np.load(base/frame) as z:
        p={k:z[k] for k in z.files if k in ('jaw','eef','quat','arm_q') or k.startswith(('agentview','robot0_eye_in_hand'))}
    old,new=[predict(base/'actual.xml',p,p['arm_q'],cmd,locate=True,inspect_gap=v) for v in (False,True)]
    gap=new.pop('aperture',None)
    for x in old,new:x.pop('seconds')
    assert old==new
    return dict(tag=tag,source=frame,goal=cmd,end=new['end'],gap=gap)

if __name__=='__main__':
    print(json.dumps([replay(*case) for case in [('C13-original','2.npz',1),('C13-original','4.npz',2),
         ('D01','7.npz',-1),('D02','6.npz',-1),('D03','2.npz',-1)]],indent=2))
