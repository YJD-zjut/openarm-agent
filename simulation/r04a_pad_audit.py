"""Post-run witness. A positive separating interval rules out pad contact, not all links."""
import gzip, json, sys
from pathlib import Path
import numpy as np
from scipy.spatial.transform import Rotation
from r03g_ledger import audit
from r03e_boxes import layout


def closing(rows,half,pad_radius):
    from itertools import groupby
    result=[]
    for _,group in groupby(rows,key=lambda r:r['key']):
        a=[r for r in group if r['action']=='close']
        if not a:continue
        xyz=np.array([r['objects']['19']['xyz'] for r in a])
        quat=np.array([r['objects']['19']['quat'] for r in a])
        z=abs(Rotation.from_quat(quat[:,[1,2,3,0]]).as_matrix()[:,2,:])@half+xyz[:,2]
        pad=np.array([r['pads'] for r in a])[:,:,2]
        result.append(dict(samples=len(a),sim_s=[a[0]['time'],a[-1]['time']],
            min_pad_bottom_minus_target_top_mm=float(1000*np.min(pad-pad_radius-z[:,None])),
            target_contact_samples=sum(any(b==19 for _,b,_ in r['fingers']) for r in a),
            opposed_samples=sum(bool(r['facts']['opposed_recent']) for r in a)))
    return result


def review(tag):
    import mujoco as mj
    from hashlib import sha256
    p=Path('r03c_data')/tag
    m=audit(tag,False)
    source=Path(m['run'])/'actual.xml'
    assert sha256(source.read_bytes()).hexdigest()==json.loads((p/'files.json').read_bytes())['actual.xml']
    model=mj.MjModel.from_xml_path(str(source))
    assert list(model.geom_bodyid[[69,72,74]])==[15,17,19]
    scene=json.loads((p/'config.json').read_bytes())['r03e_boxes']
    half=np.array(layout(scene)['shapes09'][0][1])/2
    assert np.array_equal(half,model.geom_size[74]) and model.geom_type[74]==6
    radius=float(max(model.geom_rbound[[69,72]]))
    return dict(target_half=half.tolist(),pad_radius=radius,
                close=closing(map(json.loads,gzip.open(p/'a11.jsonl.gz')),half,radius))


if __name__=='__main__':
    if not __debug__:raise RuntimeError()
    print(json.dumps({tag:review(tag) for tag in sys.argv[1:]},indent=2))
