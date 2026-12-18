"""Express measured translation separately. No inference of task, target or action."""
from pathlib import Path
import json
import hashlib
import sys
import numpy as np

def position(tcp):
    T=np.asarray(tcp['T_base_tcp'])
    if (T.shape!=(4,4) or T.dtype.kind not in 'iuf' or not np.isfinite(T).all()
        or not np.allclose(T[3],[0,0,0,1]) or not np.allclose(T[:3,:3].T@T[:3,:3],np.eye(3))
        or np.linalg.det(T[:3,:3])<=0):
        raise ValueError('T_base_tcp')
    return dict(zip(('x','y','z'),T[:3,3].tolist()))

def proposal(src,dest):
    from rua_perception.physical import infer
    raw=src.read_bytes()
    data=json.loads(raw)
    m=[m for m in data['messages'] if m['role']=='tool'][-1]
    val=json.loads(m['content'])
    xyz=position(val['tcp_pose'])
    m['content']=json.dumps(dict(tcp_position_base_m=xyz,**val),ensure_ascii=False)
    dest.mkdir(exist_ok=False)
    (dest/'source.json').write_text(json.dumps(dict(source_sha256=hashlib.sha256(raw).hexdigest(),xyz=xyz)))
    (dest/'wire.json').write_text(json.dumps(data))
    (dest/'response.json').write_text(json.dumps(infer(data),ensure_ascii=False))
if __name__=='__main__':
    proposal(Path(__file__).resolve().parents[1]/'runs/c3c575db67404be9915c86fa4dca0c03/4.request.json',Path(sys.argv[1]))
