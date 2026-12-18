"""Current aperture from registered RGB-D and robot state only, independent of intended pose."""
import json,math,hashlib
from pathlib import Path
import numpy as np
from scipy.spatial.transform import Rotation
from r03_plan import Static,visible_clouds
from r03d_aperture import aperture

def measure(xml,p):
    s=Static(xml)
    q=np.asarray(p['arm_q'],float)
    s.d.qpos[:7]=q
    s.d.qpos[7:9]=p['jaw']
    s.reset(s.d.qpos.copy())
    x,R=s.fk(q)
    if math.dist(x,p['eef'])>.001 or (R.inv()*Rotation.from_quat(p['quat'])).magnitude()>.01:
        raise ValueError('FK mismatch')
    clouds=visible_clouds(s,p)
    s.fk(q)
    return {c:aperture(s.m,s.d,v) for c,v in clouds.items()}

def replay(tag):
    src=Path('r03c_data')/tag
    run=Path('runs')/json.loads(src.with_suffix('.json').read_bytes())['id']
    hashes=json.loads((src/'files.json').read_bytes())
    def checked(f):
        assert hashlib.sha256(f.read_bytes()).hexdigest()==hashes[f.name]
        return f
    xml=checked(run/'actual.xml')
    rows=list(map(json.loads,next(src.glob('?'*32+'.jsonl')).read_bytes().splitlines()))
    for e in rows:
        if e['kind']=='sample':
            with np.load(checked(run/(str(e['source_index'])+'.npz'))) as p:
                m=measure(xml,p)
                yield dict(id=e['snapshot_id'],steps=e['state']['steps'],tcp=p['eef'].tolist(),gap=m)

if __name__=='__main__':
    import sys
    print(json.dumps({t:list(replay(t)) for t in sys.argv[1:]},indent=2))
