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
    if x.ndim!=3 or x.dtype!=np.uint8 or x.shape[0]!=4 or x.shape[1:]!=packet['rgb'].shape[:2]:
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
