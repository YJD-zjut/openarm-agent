"""Offline field-of-view coverage of the gap, no action or object label inputs."""
import json,hashlib
from pathlib import Path
from unittest.mock import patch
import numpy as np
from r03d_aperture import aperture,PAD
from r03_plan import predict

def coverage(m,d,cloud):
    report=aperture(m,d,cloud)
    if report is None:return
    a,b=np.asarray(report['inner_faces_world_m'])
    c=(a+b)/2
    R=d.geom_xmat[PAD[0]].reshape(3,3)
    h=m.geom_aabb[PAD[0],3:].copy()
    j=int(np.argmax(abs((b-a)@R)))
    h[j]=report['gap_m']/2
    u=(cloud-c)@R/h
    visible=u[(abs(u)<=1).all(axis=1)]
    # Report support of the two halves, not a contact prediction.
    counts=[int(np.count_nonzero(visible[:,j]<0)),int(np.count_nonzero(visible[:,j]>=0))]
    return dict(original=report['visible_samples'],halves=counts,
                local_gap_axis=j,local_half_mm=(h*1000).tolist(),
                extent=np.ptp(visible,axis=0).tolist() if len(visible) else None)

def compare():
    archive=Path('r03c_data')
    p=archive/'D29'
    run=Path('runs')/json.loads(p.with_suffix('.json').read_bytes())['id']
    hashes=json.loads((p/'files.json').read_bytes())
    frame=next(e['source_index'] for e in map(json.loads,next(p.glob('?'*32+'.jsonl')).read_bytes().splitlines()) if e['kind']=='sample')
    files=[run/'actual.xml',run/f'{frame}.npz']
    for f in files:assert hashlib.sha256(f.read_bytes()).hexdigest()==hashes[f.name]
    out={}
    with np.load(files[1]) as z,patch('r03d_aperture.aperture',coverage):
        for tag in ('D29','D30-z','D30-xy','D30-both'):
            cmd=json.loads((archive/(tag+'.json')).read_bytes())['commands'][1]['cmd']
            r=predict(files[0],z,z['arm_q'],cmd,inspect_gap=True)
            out[tag]=dict(peak=r['peak'],gap=r.get('aperture'))
    return out
if __name__=='__main__':print(json.dumps(compare(),indent=2))
