"""Isolated EXP02. Pixel guard delegated by caller. No task label or evaluator input."""
import hashlib
import numpy as np

FLAGS=('edge','distractor','stable','late')
def validate(spec):
    if not isinstance(spec,dict) or set(spec)!={'pixel','rgb'}:raise ValueError('watch specification')
    for key,n,high in [('pixel',2,384),('rgb',3,256)]:
        v=spec[key]
        if type(v)!=list or len(v)!=n or any(type(i)!=int or not 0<=i<high for i in v):
            raise ValueError('invalid '+key)

def sample(image,pixel):
    if image.shape!=(384,384,3) or image.dtype!=np.uint8:raise ValueError('invalid agentview')
    x,y=pixel
    return image[y,x].tolist()

def observe(image,spec):
    validate(spec)
    rgb=sample(image,spec['pixel'])
    return dict(rgb=rgb,changed=rgb!=spec['rgb'],image_sha256=hashlib.sha256(image.tobytes()).hexdigest())

def receipt(run,execution,start,end):
    import json
    row=json.loads((run/'control/audit.jsonl').read_bytes().splitlines()[-1])
    w=row['watch_result']
    if (w['execution'],w['start'],w['end'])!=(execution,start,end) or row['action']!='carry':
        raise ValueError('unbound visual monitor')
    b=w['brake']
    if b and not row['error']:
        from scipy.spatial.transform import Rotation
        from r02_motion_criteria import reached
        e=row['end46']
        dq=Rotation.from_quat(b['quat'])*Rotation.from_quat(e['quat']).inv()
        if not (start<b['step']<=end-2 and b['changed'] and b['rgb']!=row['cmd']['watch_pixel']['rgb']
                and reached(np.subtract(b['anchor'],e['eef']),dq.as_rotvec())):
            raise ValueError('unverified brake')
    return w
