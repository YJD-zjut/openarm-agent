"""Optional NPZ stream writer. Bit-exact float32 views, never depth quantization.

Filter ordering adapted from Zarr numcodecs 0.15.1 Delta then Shuffle (MIT,
upstream/numcodecs-LICENSE.txt). NumPy does both operations and zipfile writes
standard NPY members. No additional runtime package or new resident history.
"""
from hashlib import sha256
import zipfile

import numpy as np

KEY='z_delta_u32le_planes_v1'


def planes(z):
    if z.dtype.str!='<f4' or z.ndim!=2 or not z.size:
        raise ValueError('expected float32 depth')
    words=np.ascontiguousarray(z).view('<u4')
    # Keep the first pixel of each row. Modular subtraction also preserves
    # distinct NaN payloads and signed zeros. Keep four byte planes.
    delta=np.empty_like(words)
    delta[:,0]=words[:,0]
    delta[:,1:]=np.diff(words,axis=1)
    return np.ascontiguousarray(delta.view('u1').reshape(*words.shape,4).transpose(2,0,1))


def depth(packet):
    if 'z' in packet:
        if KEY in packet or 'z_raw_sha256' in packet:
            raise ValueError('ambiguous depth')
        return packet['z']
    x=packet[KEY]
    if x.ndim!=3 or x.dtype!=np.uint8 or x.shape[0]!=4 or x.shape[1:]!=(packet['rgb'].shape[:2] if 'rgb' in packet else (480,640)):
        raise ValueError('depth layout')
    delta=np.ascontiguousarray(x.transpose(1,2,0)).view('<u4')[...,0]
    z=np.cumsum(delta,dtype='<u4',axis=1).view('<f4')
    if sha256(z.tobytes()).hexdigest()!=str(packet['z_raw_sha256']):
        raise ValueError('depth fingerprint')
    return z


def save(path,*,z,**kw):
    """NPZ with unchanged non-depth keys. Exclusive creation on disk."""
    fields={**kw,KEY:planes(z),'z_raw_sha256':sha256(z.tobytes()).hexdigest()}
    with zipfile.ZipFile(path,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=1) as target:
        for key,value in fields.items():
            with target.open(key+'.npy','w') as file:
                np.save(file,value,allow_pickle=False)


class PackedHistory:
    save_stream_packet=staticmethod(save)


def audit(path):
    """Reopen every historical image through its actual consumer after closure."""
    from collections import Counter
    import json
    from types import SimpleNamespace as NS
    from rua_r04.history import frame

    proxy=NS(run=path,stream_dir=path/'stream',subscriptions={})
    rows=path/'stream.jsonl'
    files=set()
    cameras=Counter()
    size=0
    for line in rows.read_text().splitlines() if rows.exists() else []:
        row=json.loads(line)
        ref=row['reference']
        proxy.subscriptions.setdefault(ref,NS(log=[])).log.append(row)
        e,obs=frame(proxy,ref,row['revision'])
        name=row['file']
        assert e==row and obs.identity.state_id==row['state_id'] and name not in files
        p=proxy.stream_dir/name
        with np.load(p,allow_pickle=False) as g:
            assert KEY in g and 'z' not in g and 'z_raw_sha256' in g
        size+=p.stat().st_size
        files.add(name)
        cameras[obs.identity.camera]+=1
    assert files=={p.name for p in proxy.stream_dir.glob('*.npz')}
    return dict(encoding=KEY,cameras=cameras,packets=len(files),packet_bytes=size)


def feedback_audit(path):
    from collections import Counter
    from rua_r08m.foundation.signals import recall
    size=0
    cameras=Counter()
    for p in (path/'feedback').glob('*/*.npz'):
        with np.load(p,allow_pickle=False) as g:
            assert KEY in g and 'z' not in g and 'z_raw_sha256' in g
        # Full packet and PNG digests, identity, raw depth digest and an
        # actual calibrated historical read. No current snapshot is issued.
        sample=recall(path,p.parent.name,p.stem,[(320,240)])
        assert sample['action_snapshot'] is False and len(sample['points'])==1
        size+=p.stat().st_size
        cameras[p.stem]+=1
    return dict(encoding=KEY,cameras=cameras,packets=sum(cameras.values()),packet_bytes=size)
