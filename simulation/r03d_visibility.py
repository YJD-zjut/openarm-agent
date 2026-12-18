"""Privileged post-run frame exclusion only. No agent imports."""
import hashlib,json,sys,gzip
from pathlib import Path
import xml.etree.ElementTree as ET
import numpy as np
from scipy.spatial.transform import Rotation

def audit(tag,obs=None,target='21'):
    base=Path('r03c_data')/tag
    run=Path('runs')/json.loads(base.with_suffix('.json').read_bytes())['id']
    hashes=json.loads((base/'files.json').read_bytes())
    def verified(name):
        p=run/name
        assert hashlib.sha256(p.read_bytes()).hexdigest()==hashes[name]
        return p
    xml=ET.parse(verified('actual.xml'))
    if obs is None:
        times,=json.loads(Path('r03d_data/clock',tag+'.json').read_bytes())
        obs=next(f['source'] for f in reversed(times['frames'][1:]) if f['source'])
    with np.load(verified(obs)) as z:
        cam='robot0_eye_in_hand'
        K=z[cam+'_K']; T=z[cam+'_T']; stamp=float(z['time'])
        rgb=z[cam]
    with gzip.open(base/'a11.jsonl.gz') as f:
        row,=[r for r in map(json.loads,f) if r['terminal'] and abs(r['time']-stamp)<1e-8]
    name={'19':'ketchup_1_main','21':'bbq_sauce_1_main'}[target]
    geom,=xml.findall(f".//body[@name='{name}']/geom[@group='1']")
    assert geom.get('pos') is None and geom.get('quat') is None
    mesh=xml.find(".//mesh[@name='%s']"%geom.get('mesh'))
    raw=Path(mesh.get('file')).read_bytes()
    n=int(np.frombuffer(raw,'<i4',count=1)[0])
    verts=np.frombuffer(raw,'<f4',count=3*n,offset=16).reshape(n,3)*np.fromstring(mesh.get('scale'),sep=' ')
    o=row['objects'][target]
    world=Rotation.from_quat(np.roll(o['quat'],-1)).apply(verts)+o['xyz']
    local=(world-T[:3,3])@T[:3,:3]
    assert (local[:,2]>0).all()
    uv=local@K.T
    x=uv[:,0]/uv[:,2]
    y=uv[:,1]/uv[:,2]
    return dict(tag=tag,time=stamp,vertices=n,source=obs,x_pixels=[float(x.min()),float(x.max())],y_pixels=[float(y.min()),float(y.max())],
        entirely_below=bool(y.min()>rgb.shape[0]),mesh_sha=hashlib.sha256(raw).hexdigest(),
        wrist_sha=hashlib.sha256(rgb.tobytes()).hexdigest())
if __name__=='__main__':print(json.dumps([audit(t) for t in sys.argv[1:]],indent=2))
