"""Verify task-specific pose diversity offline. No model inputs."""
import json,hashlib,zipfile,pickletools
from pathlib import Path
import numpy as np
import mujoco as mj
from r03d_layout import ROOT,SOURCE

def audit():
    ref=Path('r03c_data/D11')
    xml=Path('runs')/json.loads(ref.with_suffix('.json').read_bytes())['id']/'actual.xml'
    assert hashlib.sha256(xml.read_bytes()).hexdigest()==json.loads((ref/'files.json').read_bytes())['actual.xml']
    m=mj.MjModel.from_xml_path(str(xml))
    f=next(Path('../../v10/benchmark/lib').glob('python*/site-packages/libero/libero/init_files/libero_object/pick_up_the_ketchup*.pruned_init'))
    assert hashlib.sha256(f.read_bytes()).hexdigest()==SOURCE
    with zipfile.ZipFile(f) as z:
        blob,=(v.encode('latin1') for op,v,_ in pickletools.genops(z.read('archive/data.pkl'))
               if op.name=='BINUNICODE' and len(v)==44000)
    states=np.frombuffer(blob,dtype='<f8').reshape(50,110)
    for k,i in [(3302,29),(3502,6),(5100,0),(5101,1)]:
        assert np.array_equal(np.load(ROOT/str(k)/'states.npy',allow_pickle=False),states[i:i+1])
    out={}
    for name in ('ketchup_1_main','bbq_sauce_1_main','basket_1_main'):
        j=m.body(name).jntadr[0]
        assert m.jnt_type[j]==mj.mjtJoint.mjJNT_FREE
        offset=1+m.jnt_qposadr[j]
        pose=states[:,offset:offset+7]
        out[name]=dict(offset=int(offset),unique_xy=len(np.unique(pose[:,:2],axis=0)),
            distinct_raw_poses=len(np.unique(pose,axis=0)),span=np.ptp(pose,axis=0).tolist())
    return out
if __name__=='__main__':print(json.dumps(audit(),indent=2))
